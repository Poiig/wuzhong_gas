#!/usr/bin/env python3
"""Home Assistant command_line 用：仅标准库，输出最近一期燃气缴费 JSON。

隐私：CustomerGuid 不要写进本文件。优先级：
1) 环境变量 WG_CUSTOMER_GUID
2) /config/wuzhong_gas_guid.txt（一行 GUID）
3) 同目录 ../wuzhong_gas_guid.txt
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = os.environ.get(
    "WG_BASE_URL", "http://wechat.szwzgas.com/Template1/WebForm"
).rstrip("/")
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.0"
)

CHARGE_RE = re.compile(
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


def _load_guid() -> str:
    env = (os.environ.get("WG_CUSTOMER_GUID") or "").strip()
    if env:
        return env
    candidates = [
        Path("/config/wuzhong_gas_guid.txt"),
        Path(__file__).resolve().parent.parent / "wuzhong_gas_guid.txt",
        Path(__file__).resolve().parent / "wuzhong_gas_guid.txt",
    ]
    for path in candidates:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    raise SystemExit("missing WG_CUSTOMER_GUID / wuzhong_gas_guid.txt")


def _get(path: str, params: dict) -> str:
    url = f"{BASE}/{path.lstrip('/')}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urlopen(req, timeout=20) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace")


def _span_id(html: str, elem_id: str) -> str:
    m = re.search(rf'id="{re.escape(elem_id)}"[^>]*>([^<]*)<', html, re.I)
    return m.group(1).strip() if m else ""


def main() -> None:
    guid = _load_guid()
    detail = _get("MyDetail.aspx", {"CustomerGuid": guid})
    charge = _get(
        "ResCopyChargeList.aspx", {"CustomerGuid": guid, "SearchType": ""}
    )
    m = CHARGE_RE.search(charge)
    if not m:
        raise SystemExit("parse charge list failed")
    d = m.groupdict()
    customer_id = _span_id(detail, "lblCustomerID")
    balance = _span_id(detail, "lblForeheadPool")
    step = _span_id(detail, "lblLadderName")
    out = {
        "amount": float(d["amount"]),
        "volume": float(d["volume"]),
        "reading": float(d["curr"]),
        "prev_reading": float(d["prev"]),
        "period": d["period"],
        "pay_date": d["pay_date"],
        "copy_date": d["copy_date"],
        "meter": d["meter"].strip(),
        "customer_id": customer_id,
        "balance": float(balance) if balance != "" else None,
        "step_name": step,
        "address": _span_id(detail, "lblAddress"),
    }
    json.dump(out, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
