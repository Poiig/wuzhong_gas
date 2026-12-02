"""轻量 Web 仪表盘：供 HA Add-on Ingress / 侧栏展示。

仅用标准库，避免再引入 Web 框架。
"""
from __future__ import annotations

import json
import logging
import os
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from const import get_data_dir

_STATIC = Path(__file__).resolve().parent / "static" / "dashboard"
_server: Optional[ThreadingHTTPServer] = None
_thread: Optional[threading.Thread] = None

# 由 main 注册，避免仪表盘与主循环各建一套连接
_fetcher = None
_updator = None
_run_once: Optional[Callable] = None
_fetch_lock = threading.Lock()
_fetch_state: dict[str, Any] = {"running": False, "last_error": "", "last_ok_at": ""}


def register(fetcher, updator, run_once_fn: Callable) -> None:
    global _fetcher, _updator, _run_once
    _fetcher = fetcher
    _updator = updator
    _run_once = run_once_fn


def _enabled() -> bool:
    return str(os.getenv("WEB_DASHBOARD", "true")).strip().lower() in (
        "true",
        "1",
        "yes",
        "on",
    )


def _port() -> int:
    return int(os.getenv("WEB_DASHBOARD_PORT", "8099") or 8099)


def _cache_path() -> Path:
    return Path(get_data_dir()) / "wuzhong_gas_cache.json"


def _load_snapshot() -> Optional[dict]:
    path = _cache_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logging.warning("读取缓存失败: %s", e)
        return None
    if not data:
        return None
    # 单户：取第一户
    first = next(iter(data.values()))
    return first if isinstance(first, dict) else None


def _season_of(period: str) -> str:
    """账期 YYYYMM → 季节标签（供仪表盘筛选）。"""
    if len(period) < 6:
        return "未知"
    try:
        month = int(period[4:6])
    except ValueError:
        return "未知"
    if month in (12, 1, 2):
        return "冬季"
    if month in (3, 4, 5):
        return "春季"
    if month in (6, 7, 8):
        return "夏季"
    if month in (9, 10, 11):
        return "秋季"
    return "未知"


def _build_reports(bills: list) -> dict:
    """从账单生成多维报表：趋势、单价、环比、季节、年份与洞察标签。"""
    rows = [b for b in (bills or []) if isinstance(b, dict) and b.get("period")]
    rows = sorted(rows, key=lambda b: str(b.get("period") or ""))

    labels: list[str] = []
    usage: list[float] = []
    charge: list[float] = []
    reading: list[float] = []
    unit_price: list[float | None] = []
    seasons: list[str] = []
    years_each: list[str] = []
    mom_usage: list[float | None] = []
    mom_charge: list[float | None] = []
    mom_unit: list[float | None] = []
    series: list[dict] = []

    for i, b in enumerate(rows):
        period = str(b.get("period") or "")
        u = float(b.get("usage_m3") or 0)
        c = float(b.get("charge") or 0)
        r = float(b.get("curr_reading") or 0)
        price = round(c / u, 3) if u > 0 else None
        year = period[:4] if len(period) >= 4 else "未知"
        season = _season_of(period)

        du = None
        dc = None
        dp = None
        if i > 0 and usage[i - 1] > 0:
            du = round((u - usage[i - 1]) / usage[i - 1] * 100, 1)
        if i > 0 and charge[i - 1] > 0:
            dc = round((c - charge[i - 1]) / charge[i - 1] * 100, 1)
        prev_price = unit_price[i - 1] if i > 0 else None
        if price is not None and prev_price:
            dp = round((price - prev_price) / prev_price * 100, 1)

        labels.append(period)
        usage.append(u)
        charge.append(c)
        reading.append(r)
        unit_price.append(price)
        seasons.append(season)
        years_each.append(year)
        mom_usage.append(du)
        mom_charge.append(dc)
        mom_unit.append(dp)
        series.append(
            {
                "period": period,
                "year": year,
                "season": season,
                "usage": u,
                "charge": c,
                "reading": r,
                "unit_price": price,
                "mom_usage_pct": du,
                "mom_charge_pct": dc,
                "mom_unit_pct": dp,
                "pay_date": b.get("pay_date") or "",
                "copy_date": b.get("copy_date") or "",
            }
        )

    by_year: dict[str, dict[str, float]] = {}
    by_season: dict[str, dict[str, float]] = {}
    for item in series:
        yb = by_year.setdefault(item["year"], {"usage": 0.0, "charge": 0.0, "count": 0})
        yb["usage"] += item["usage"]
        yb["charge"] += item["charge"]
        yb["count"] += 1
        sb = by_season.setdefault(item["season"], {"usage": 0.0, "charge": 0.0, "count": 0})
        sb["usage"] += item["usage"]
        sb["charge"] += item["charge"]
        sb["count"] += 1

    years = sorted(by_year.keys())
    season_order = ["春季", "夏季", "秋季", "冬季", "未知"]
    season_labels = [s for s in season_order if s in by_season]

    n = len(usage)
    avg_usage = round(sum(usage) / n, 1) if n else 0.0
    avg_charge = round(sum(charge) / n, 2) if n else 0.0
    priced = [p for p in unit_price if p is not None]
    avg_unit = round(sum(priced) / len(priced), 3) if priced else None

    max_u_i = usage.index(max(usage)) if usage else -1
    min_u_i = usage.index(min(usage)) if usage else -1
    max_c_i = charge.index(max(charge)) if charge else -1
    min_c_i = charge.index(min(charge)) if charge else -1

    tags: list[dict] = []
    if max_u_i >= 0:
        tags.append({"kind": "peak_usage", "label": f"气量最高 {labels[max_u_i]}", "period": labels[max_u_i], "value": usage[max_u_i]})
    if min_u_i >= 0 and min_u_i != max_u_i:
        tags.append({"kind": "low_usage", "label": f"气量最低 {labels[min_u_i]}", "period": labels[min_u_i], "value": usage[min_u_i]})
    if max_c_i >= 0:
        tags.append({"kind": "peak_charge", "label": f"气费最高 {labels[max_c_i]}", "period": labels[max_c_i], "value": charge[max_c_i]})
    if priced:
        max_p = max(priced)
        max_p_i = unit_price.index(max_p)
        tags.append({"kind": "peak_unit", "label": f"单价最高 {labels[max_p_i]}", "period": labels[max_p_i], "value": max_p})
    if mom_usage and mom_usage[-1] is not None:
        last = mom_usage[-1]
        kind = "mom_up" if last >= 0 else "mom_down"
        tags.append({"kind": kind, "label": f"最近环比 {last:+.1f}%", "period": labels[-1], "value": last})

    from datetime import datetime

    cy = str(datetime.now().year)
    y_row = by_year.get(cy) or {}
    y_count = int(y_row.get("count") or 0)
    year_avg_usage = round(y_row["usage"] / y_count, 1) if y_count else None
    year_avg_charge = round(y_row["charge"] / y_count, 2) if y_count else None

    insights = {
        "count": n,
        "avg_usage": avg_usage,
        "avg_charge": avg_charge,
        "avg_unit_price": avg_unit,
        "total_usage": round(sum(usage), 1),
        "total_charge": round(sum(charge), 2),
        "year_avg_usage": year_avg_usage,
        "year_avg_charge": year_avg_charge,
        "year_avg_count": y_count,
        "year_avg_year": cy,
        "max_usage_period": labels[max_u_i] if max_u_i >= 0 else "",
        "min_usage_period": labels[min_u_i] if min_u_i >= 0 else "",
        "max_charge_period": labels[max_c_i] if max_c_i >= 0 else "",
        "min_charge_period": labels[min_c_i] if min_c_i >= 0 else "",
        "latest_mom_usage_pct": mom_usage[-1] if mom_usage else None,
        "latest_mom_charge_pct": mom_charge[-1] if mom_charge else None,
    }

    return {
        "labels": labels,
        "usage": usage,
        "charge": charge,
        "reading": reading,
        "unit_price": unit_price,
        "seasons": seasons,
        "years_each": years_each,
        "mom_usage_pct": mom_usage,
        "mom_charge_pct": mom_charge,
        "mom_unit_pct": mom_unit,
        "series": series,
        "years": years,

        "year_usage": [round(by_year[y]["usage"], 1) for y in years],
        "year_charge": [round(by_year[y]["charge"], 2) for y in years],
        "year_count": [int(by_year[y]["count"]) for y in years],
        "season_labels": season_labels,
        "season_usage": [round(by_season[s]["usage"], 1) for s in season_labels],
        "season_charge": [round(by_season[s]["charge"], 2) for s in season_labels],
        "season_count": [int(by_season[s]["count"]) for s in season_labels],
        "insights": insights,
        "tags": tags,
    }


def _status_payload() -> dict:
    snap = _load_snapshot() or {}
    bills = snap.get("bills") or []
    reports = _build_reports(bills)
    # 月均以抓取端按抄表日摊算为准（含一月跨年），覆盖报表里按账期年粗算的值
    insights = dict(reports.get("insights") or {})
    if snap.get("year_avg_usage") is not None:
        insights["year_avg_usage"] = snap.get("year_avg_usage")
        insights["year_avg_charge"] = snap.get("year_avg_charge")
        insights["year_avg_count"] = snap.get("year_avg_count")
        insights["year_avg_year"] = snap.get("year_avg_year")
        reports["insights"] = insights
    return {
        "ok": True,
        "fetch": dict(_fetch_state),
        "mqtt_host": (os.getenv("MQTT_HOST") or "").strip(),
        "hass_url": (os.getenv("HASS_URL") or "").strip(),
        "job_start_time": os.getenv("JOB_START_TIME", "08:00"),
        "version": os.getenv("VERSION", "dev"),
        "customer_id": snap.get("customer_id") or "",
        "address": snap.get("address") or "",
        "fetched_at": snap.get("fetched_at") or "",
        "balance": snap.get("balance"),
        "step_name": snap.get("step_name") or "",
        "step_stage": snap.get("step_stage"),
        "meter": snap.get("meter") or "",
        "meter_type": snap.get("meter_type") or "",
        "total_usage": snap.get("total_usage", snap.get("window_usage")),
        "total_charge": snap.get("total_charge", snap.get("window_charge")),
        "window_usage": snap.get("total_usage", snap.get("window_usage")),
        "window_charge": snap.get("total_charge", snap.get("window_charge")),
        "latest": (bills[0] if bills else None),
        "bills": bills,
        "reports": reports,
    }


def _trigger_fetch() -> dict:
    if _run_once is None or _fetcher is None:
        return {"ok": False, "error": "抓取器未就绪"}
    if not _fetch_lock.acquire(blocking=False):
        return {"ok": False, "error": "正在抓取中"}
    _fetch_state["running"] = True
    _fetch_state["last_error"] = ""

    def _job():
        try:
            ok = _run_once(_fetcher, _updator)
            from datetime import datetime

            if ok:
                _fetch_state["last_ok_at"] = datetime.now().isoformat(timespec="seconds")
            else:
                _fetch_state["last_error"] = "抓取返回失败"
        except Exception as e:
            _fetch_state["last_error"] = str(e)
            logging.exception("仪表盘触发抓取失败: %s", e)
        finally:
            _fetch_state["running"] = False
            _fetch_lock.release()

    threading.Thread(target=_job, name="gas-fetch", daemon=True).start()
    return {"ok": True, "started": True}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        logging.debug("dashboard: " + fmt, *args)

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, raw, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/api/status", "/api/snapshot"):
            self._json(200, _status_payload())
            return
        if path == "/" or path == "/index.html":
            self._serve_file(_STATIC / "index.html", "text/html; charset=utf-8")
            return
        # static
        rel = path.lstrip("/")
        target = (_STATIC / rel).resolve()
        if not str(target).startswith(str(_STATIC.resolve())):
            self._json(403, {"ok": False, "error": "forbidden"})
            return
        if target.is_file():
            ctype = "text/plain; charset=utf-8"
            if target.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif target.suffix == ".js":
                ctype = "application/javascript; charset=utf-8"
            elif target.suffix == ".svg":
                ctype = "image/svg+xml"
            self._serve_file(target, ctype)
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/fetch":
            self._json(200, _trigger_fetch())
            return
        self._json(404, {"ok": False, "error": "not found"})

    def _serve_file(self, path: Path, content_type: str) -> None:
        if not path.is_file():
            self._json(404, {"ok": False, "error": "missing index.html"})
            return
        self._send(200, path.read_bytes(), content_type)


def run_in_thread() -> None:
    """后台启动仪表盘；失败只打日志，不影响抓取主循环。"""
    global _server, _thread
    if not _enabled():
        logging.info("Web 仪表盘已关闭（WEB_DASHBOARD=false）")
        return
    if _thread and _thread.is_alive():
        return
    port = _port()

    def _serve():
        global _server
        try:
            _server = ThreadingHTTPServer(("0.0.0.0", port), _Handler)
            logging.info("Web 仪表盘监听 0.0.0.0:%s（HA Ingress / 侧栏）", port)
            _server.serve_forever(poll_interval=0.5)
        except Exception:
            logging.error("Web 仪表盘启动失败:\n%s", traceback.format_exc())

    _thread = threading.Thread(target=_serve, name="gas-dashboard", daemon=True)
    _thread.start()
