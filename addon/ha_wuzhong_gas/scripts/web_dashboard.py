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


def _build_reports(bills: list) -> dict:
    """从账单生成报表序列：按账期升序，供柱状/折线趋势图。"""
    rows = [b for b in (bills or []) if isinstance(b, dict) and b.get("period")]
    rows = sorted(rows, key=lambda b: str(b.get("period") or ""))
    labels = [str(b.get("period") or "") for b in rows]
    usage = [float(b.get("usage_m3") or 0) for b in rows]
    charge = [float(b.get("charge") or 0) for b in rows]
    reading = [float(b.get("curr_reading") or 0) for b in rows]

    by_year: dict[str, dict[str, float]] = {}
    for b in rows:
        period = str(b.get("period") or "")
        year = period[:4] if len(period) >= 4 else "未知"
        bucket = by_year.setdefault(year, {"usage": 0.0, "charge": 0.0, "count": 0})
        bucket["usage"] += float(b.get("usage_m3") or 0)
        bucket["charge"] += float(b.get("charge") or 0)
        bucket["count"] += 1

    years = sorted(by_year.keys())
    return {
        "labels": labels,
        "usage": usage,
        "charge": charge,
        "reading": reading,
        "years": years,
        "year_usage": [round(by_year[y]["usage"], 1) for y in years],
        "year_charge": [round(by_year[y]["charge"], 2) for y in years],
        "year_count": [int(by_year[y]["count"]) for y in years],
    }


def _status_payload() -> dict:
    snap = _load_snapshot() or {}
    bills = snap.get("bills") or []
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
        "reports": _build_reports(bills),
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
