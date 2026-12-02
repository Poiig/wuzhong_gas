"""抓取并解析燃气个人信息、缴费记录；字段与微信端 ASPX 页面一致。"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional

from client import WuzhongGasClient


def _f(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def _span_by_id(html: str, elem_id: str) -> str:
    m = re.search(
        rf'id="{re.escape(elem_id)}"[^>]*>([^<]*)<',
        html,
        re.I,
    )
    return (m.group(1).strip() if m else "")


def _label_value(html: str, label: str) -> str:
    """匹配「标签</h3>…<span>值</span>」结构（无固定 id 的字段）。"""
    m = re.search(
        rf"{re.escape(label)}</h3>\s*<div class=\"right\">\s*<span>([^<]*)</span>",
        html,
        re.S,
    )
    return (m.group(1).strip() if m else "")


def _step_stage(name: str) -> int:
    mapping = {"一": 1, "二": 2, "三": 3, "四": 4}
    for k, v in mapping.items():
        if k in (name or ""):
            return v
    m = re.search(r"(\d+)", name or "")
    return int(m.group(1)) if m else 1


@dataclass
class ChargeRow:
    period: str
    pay_date: str
    charge: float
    usage_m3: float
    meter: str
    prev_reading: float
    curr_reading: float
    copy_date: str


@dataclass
class GasSnapshot:
    customer_guid: str
    customer_id: str = ""
    address: str = ""
    balance: Optional[float] = None
    meter: str = ""
    meter_type: str = ""
    last_copy_time: str = ""
    detail_reading: Optional[float] = None
    deduct_volume: Optional[float] = None
    supplement_volume: Optional[float] = None
    step_name: str = ""
    bills: list[ChargeRow] = field(default_factory=list)
    fetched_at: str = ""

    @property
    def latest_bill(self) -> Optional[ChargeRow]:
        return self.bills[0] if self.bills else None

    @property
    def total_usage(self) -> float:
        """已拉取账单的气量汇总（不是表底读数）。"""
        return round(sum(b.usage_m3 for b in self.bills), 3)

    @property
    def total_charge(self) -> float:
        """已拉取账单的气费汇总。"""
        return round(sum(b.charge for b in self.bills), 2)

    # 兼容旧缓存字段名
    @property
    def window_usage(self) -> float:
        return self.total_usage

    @property
    def window_charge(self) -> float:
        return self.total_charge

    def year_averages(self, year: int | None = None) -> tuple[Optional[float], Optional[float], int, str]:
        """今年月均气量/气费：按抄表日区间归属。

        用量落在「上期抄表日 → 本期抄表日」。一月账单常跨年，只把落在今年内的天数摊进来，
        再除以今年实际覆盖的自然月数（不是简单按账期条数平均）。
        """
        from datetime import date, timedelta

        y = year or datetime.now().year
        y_s = str(y)
        year_start = date(y, 1, 1)
        year_end = date(y, 12, 31)

        def _day(raw: str) -> Optional[date]:
            s = (raw or "").strip()
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
                try:
                    d = datetime.strptime(s, fmt)
                    return date(d.year, d.month, d.day)
                except ValueError:
                    continue
            return None

        ordered = sorted(
            (b for b in self.bills if _day(b.copy_date)),
            key=lambda b: _day(b.copy_date) or date.min,
        )
        if not ordered:
            return None, None, 0, y_s

        total_u = 0.0
        total_c = 0.0
        first_in: Optional[date] = None
        last_in: Optional[date] = None

        for i, bill in enumerate(ordered):
            end = _day(bill.copy_date)
            if end is None:
                continue
            if i > 0:
                start = _day(ordered[i - 1].copy_date)
            else:
                # 列表里没有上期时，按双月抄表回推约 60 天
                start = end - timedelta(days=60)
            if start is None or end <= start:
                continue

            clip_start = max(start, year_start)
            clip_end = min(end, year_end)
            if clip_end <= clip_start:
                continue

            full_days = (end - start).days
            clip_days = (clip_end - clip_start).days
            if full_days <= 0 or clip_days <= 0:
                continue

            frac = clip_days / full_days
            total_u += float(bill.usage_m3) * frac
            total_c += float(bill.charge) * frac
            if first_in is None or clip_start < first_in:
                first_in = clip_start
            if last_in is None or clip_end > last_in:
                last_in = clip_end

        if first_in is None or last_in is None:
            return None, None, 0, y_s

        months = (last_in.year - first_in.year) * 12 + last_in.month - first_in.month + 1
        if months <= 0:
            return None, None, 0, y_s
        return round(total_u / months, 1), round(total_c / months, 2), months, y_s

    def step_stage(self) -> int:
        return _step_stage(self.step_name)

    def entity_key(self) -> str:
        """实体后缀优先用户号，其次表号，最后 GUID 末四位。"""
        for candidate in (self.customer_id, self.meter, self.customer_guid):
            digits = re.sub(r"\D", "", candidate or "")
            if len(digits) >= 4:
                return digits
        return (self.customer_guid or "0000")[-4:]

    def to_dict(self) -> dict:
        avg_u, avg_c, avg_n, avg_y = self.year_averages()
        return {
            **asdict(self),
            "total_usage": self.total_usage,
            "total_charge": self.total_charge,
            "window_usage": self.total_usage,  # 兼容旧仪表盘/缓存
            "window_charge": self.total_charge,
            "step_stage": self.step_stage(),
            "entity_key": self.entity_key(),
            "year_avg_usage": avg_u,
            "year_avg_charge": avg_c,
            "year_avg_count": avg_n,
            "year_avg_year": avg_y,
        }


_CHARGE_RE = re.compile(
    r'<h4 class="mui-ellipsis-2">(?P<period>\d{6})</h4>.*?'
    r'<span class="mui-h5">(?P<pay_date>\d{4}-\d{2}-\d{2})</span>.*?'
    r'<h4 class="mui-ellipsis-2"[^>]*>(?P<amount>[\d.]+)</h4>\s*'
    r'<span class="mui-h5">缴费金额</span>.*?'
    r'<h4 class="mui-ellipsis-2">(?P<volume>[\d.]+)</h4>\s*'
    r'<span class="mui-h5">用\(购\)气量</span>.*?'
    r'表编号</h4>.*?<span class="mui-h5">(?P<meter>[^<]+)</span>.*?'
    r'上期读数</h4>.*?<span class="mui-h5">(?P<prev>[\d.]+)</span>.*?'
    r'本期读数</h4>.*?<span class="mui-h5">(?P<curr>[\d.]+)</span>.*?'
    r'抄表时间</h4>.*?<span class="mui-h5">(?P<copy_date>\d{4}-\d{2}-\d{2})</span>',
    re.S,
)


def parse_charge_list(html: str) -> list[ChargeRow]:
    rows: list[ChargeRow] = []
    for m in _CHARGE_RE.finditer(html or ""):
        d = m.groupdict()
        rows.append(
            ChargeRow(
                period=d["period"],
                pay_date=d["pay_date"],
                charge=_f(d["amount"]),
                usage_m3=_f(d["volume"]),
                meter=(d["meter"] or "").strip(),
                prev_reading=_f(d["prev"]),
                curr_reading=_f(d["curr"]),
                copy_date=d["copy_date"],
            )
        )
    return rows


def parse_my_detail(html: str, snap: GasSnapshot) -> None:
    snap.customer_id = _span_by_id(html, "lblCustomerID") or snap.customer_id
    snap.address = _span_by_id(html, "lblAddress") or snap.address
    bal = _span_by_id(html, "lblForeheadPool")
    if bal != "":
        snap.balance = _f(bal)
    snap.step_name = _span_by_id(html, "lblLadderName") or snap.step_name
    snap.meter = _label_value(html, "表号") or snap.meter
    snap.meter_type = _label_value(html, "表类型") or snap.meter_type
    snap.last_copy_time = _label_value(html, "上次抄表时间") or snap.last_copy_time
    reading = _label_value(html, "上期读数")
    if reading != "":
        snap.detail_reading = _f(reading)
    deduct = _label_value(html, "抵扣量")
    if deduct != "":
        snap.deduct_volume = _f(deduct)
    supplement = _label_value(html, "增补气量")
    if supplement != "":
        snap.supplement_volume = _f(supplement)


class GasFetcher:
    def __init__(self, client: WuzhongGasClient):
        self.client = client

    def fetch(self) -> GasSnapshot:
        snap = GasSnapshot(
            customer_guid=self.client.customer_guid,
            fetched_at=datetime.now().isoformat(timespec="seconds"),
        )

        try:
            detail_html = self.client.fetch_my_detail_html()
            parse_my_detail(detail_html, snap)
        except Exception as e:
            logging.warning("个人信息页拉取失败: %s", e)

        try:
            charge_html = self.client.fetch_charge_list_html()
            snap.bills = parse_charge_list(charge_html)
            if snap.bills and not snap.meter:
                snap.meter = snap.bills[0].meter
        except Exception as e:
            logging.error("缴费记录拉取失败: %s", e)

        logging.info(
            "抓取完成 户号=%s 账单=%d 余额=%s 汇总气量=%.1f 阶梯=%s",
            snap.customer_id or "?",
            len(snap.bills),
            snap.balance,
            snap.total_usage,
            snap.step_name or "?",
        )
        return snap
