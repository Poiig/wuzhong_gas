"""首次把缴费表底写入 HA 长期统计，供能源仪表盘用气报表。

依赖 HASS_URL + HASS_TOKEN。MQTT 只管当前值，历史只能走 recorder/import_statistics。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import websockets

from const import METER_READING_SENSOR_NAME, USAGE_UNIT, get_data_dir
from fetcher import ChargeRow, GasSnapshot


def _flag_path(key: str) -> str:
    safe = "".join(c if c.isalnum() else "_" for c in key)[:64]
    return os.path.join(get_data_dir(), f"ha_stats_imported_{safe}.json")


def _tz() -> timezone:
    hours = int(os.getenv("HA_TZ_OFFSET_HOURS", "8") or 8)
    return timezone(timedelta(hours=hours))


def _parse_start(bill: ChargeRow, tz: timezone) -> datetime:
    raw = (bill.copy_date or bill.pay_date or "").strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            d = datetime.strptime(raw, fmt)
            return datetime(d.year, d.month, d.day, 0, 0, tzinfo=tz)
        except ValueError:
            pass
    period = (bill.period or "").strip()
    if len(period) >= 6 and period[:6].isdigit():
        y, m = int(period[:4]), int(period[4:6])
        return datetime(y, m, 1, 0, 0, tzinfo=tz)
    raise ValueError(f"无法解析账期: period={bill.period!r} copy_date={bill.copy_date!r}")


def build_meter_stats(bills: Iterable[ChargeRow]) -> list[dict[str, Any]]:
    ordered = sorted((b for b in bills if b.period), key=lambda b: str(b.period))
    if not ordered:
        return []
    tz = _tz()
    baseline = float(ordered[0].prev_reading)
    first = str(ordered[0].period)
    y, m = int(first[:4]), int(first[4:6])
    stats: list[dict[str, Any]] = [
        {
            "start": datetime(y, m, 1, 0, 0, tzinfo=tz).isoformat(),
            "state": baseline,
            "sum": 0.0,
        }
    ]
    for bill in ordered:
        start = _parse_start(bill, tz)
        reading = float(bill.curr_reading)
        stats.append(
            {
                "start": start.isoformat(),
                "state": reading,
                "sum": round(reading - baseline, 3),
            }
        )
    return stats


async def _ws_import_statistics(
    hass_url: str,
    token: str,
    metadata: dict,
    stats: list[dict],
) -> None:
    base = hass_url.rstrip("/")
    if base.startswith("https://"):
        ws_url = "wss://" + base[len("https://") :] + "/api/websocket"
    elif base.startswith("http://"):
        ws_url = "ws://" + base[len("http://") :] + "/api/websocket"
    else:
        ws_url = base + "/api/websocket"

    async with websockets.connect(ws_url, open_timeout=15, close_timeout=5) as ws:
        hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if hello.get("type") != "auth_required":
            raise RuntimeError(f"意外握手: {hello}")
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        auth = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if auth.get("type") != "auth_ok":
            raise RuntimeError(f"HA 鉴权失败: {auth}")

        msg_id = 1
        await ws.send(
            json.dumps(
                {
                    "id": msg_id,
                    "type": "recorder/import_statistics",
                    "metadata": metadata,
                    "stats": stats,
                }
            )
        )
        while True:
            raw = json.loads(await asyncio.wait_for(ws.recv(), timeout=60))
            if raw.get("id") != msg_id:
                continue
            if raw.get("success") is False:
                raise RuntimeError(f"导入失败: {raw.get('error')}")
            if raw.get("type") == "result" or raw.get("success") is True:
                return


def maybe_import_history(snap: GasSnapshot) -> bool:
    mode = (os.getenv("IMPORT_HA_HISTORY") or "true").strip().lower()
    if mode in ("false", "0", "no", "off"):
        return False

    hass_url = (os.getenv("HASS_URL") or "").strip()
    token = (os.getenv("HASS_TOKEN") or "").strip()
    if not hass_url or not token:
        logging.info("跳过历史导入：请配置 HASS_URL + HASS_TOKEN（MQTT 无法回填历史）")
        return False

    key = snap.customer_id or snap.customer_guid
    flag = _flag_path(key)
    if mode != "force" and os.path.isfile(flag):
        logging.info("历史统计已导入过（%s），跳过", flag)
        return False

    if not snap.bills:
        logging.warning("无缴费记录，无法导入历史")
        return False

    entity_id = METER_READING_SENSOR_NAME + f"_{snap.entity_key()[-4:]}"
    stats = build_meter_stats(snap.bills)
    if len(stats) < 2:
        logging.warning("统计点不足，跳过导入")
        return False

    metadata = {
        "has_mean": False,
        "has_sum": True,
        "name": "燃气表读数",
        "source": "recorder",
        "statistic_id": entity_id,
        "unit_of_measurement": USAGE_UNIT,
    }

    try:
        asyncio.run(_ws_import_statistics(hass_url, token, metadata, stats))
    except Exception as e:
        logging.error("HA 历史导入失败: %s", e)
        return False

    try:
        with open(flag, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "customer_guid": snap.customer_guid,
                    "customer_id": snap.customer_id,
                    "entity_id": entity_id,
                    "points": len(stats),
                    "periods": [b.period for b in sorted(snap.bills, key=lambda x: x.period)],
                    "imported_at": datetime.now().isoformat(timespec="seconds"),
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception as e:
        logging.warning("写入导入标记失败（下次可能重复导入）: %s", e)

    logging.info(
        "已导入 HA 用气历史 %s：%d 个点，账期 %s",
        entity_id,
        len(stats),
        [b.period for b in sorted(snap.bills, key=lambda x: str(x.period))],
    )
    return True
