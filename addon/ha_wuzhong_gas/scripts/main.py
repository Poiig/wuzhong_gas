"""吴中燃气定时抓取入口：MQTT Discovery 优先，其次 REST；可选 Web 仪表盘。"""
from __future__ import annotations

import json
import logging
import os
import random
import sys
import time
import traceback
from datetime import datetime, timedelta

import schedule

from client import WuzhongGasClient
from const import REPO_URL, get_data_dir, load_project_env
from fetcher import GasFetcher


def logger_init(level: str = "INFO") -> None:
    # 强制打到 stdout，HA Add-on 日志才能稳定看见
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))


def _truthy(v, default: bool = False) -> bool:
    if v is None:
        return default
    return str(v).strip().strip('"').strip("'").lower() in ("true", "1", "yes", "on")


def _load_addon_options() -> None:
    path = "/data/options.json"
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        options = json.load(f)
    for key, value in options.items():
        os.environ[key.upper() if key.islower() else key] = str(value)
        os.environ[key] = str(value)
    logging.info("当前以 Home Assistant Add-on 形式运行")


def _build_updator():
    enable = _truthy(os.getenv("ENABLE_HA_PUSH"), True)
    mqtt_host = (os.getenv("MQTT_HOST") or "").strip()
    hass_url = (os.getenv("HASS_URL") or "").strip()
    if not enable:
        logging.info("Home Assistant 推送已禁用")
        return None
    if mqtt_host:
        from mqtt_sensor_updator import MQTTSensorUpdator

        logging.info("使用 MQTT Discovery 推送: %s", mqtt_host)
        return MQTTSensorUpdator()
    if hass_url:
        from sensor_updator import SensorUpdator

        logging.info("使用 REST API 推送: %s", hass_url)
        return SensorUpdator()
    logging.info("未配置 MQTT_HOST / HASS_URL，仅抓取不推送")
    return None


def _build_fetcher() -> GasFetcher:
    guid = (
        os.getenv("WG_CUSTOMER_GUID")
        or os.getenv("CUSTOMER_GUID")
        or os.getenv("customer_guid")
        or ""
    ).strip()
    if not guid:
        raise RuntimeError("请配置 WG_CUSTOMER_GUID（微信端 URL 里的 CustomerGuid）")
    kwargs = {"customer_guid": guid}
    base_url = (os.getenv("WG_BASE_URL") or "").strip()
    if base_url:
        kwargs["base_url"] = base_url
    return GasFetcher(WuzhongGasClient(**kwargs))


def _log_snapshot(snap) -> None:
    """把本次抓取关键结果打到日志，方便在 Add-on 日志页核对。"""
    bill = snap.latest_bill
    logging.info("-------- 抓取结果 --------")
    logging.info(
        "户号=%s 地址=%s 表号=%s 阶梯=%s",
        snap.customer_id or "?",
        snap.address or "?",
        snap.meter or "?",
        snap.step_name or "?",
    )
    logging.info("余额=%.2f 元  近窗气量=%.1f m³  近窗气费=%.2f 元  账单=%d 条",
                 float(snap.balance or 0),
                 float(snap.window_usage or 0),
                 float(snap.window_charge or 0),
                 len(snap.bills))
    if bill:
        logging.info(
            "最近账期 %s：气费 %.2f 元 / 气量 %.1f m³ / 读数 %.1f→%.1f / 缴费日 %s / 抄表 %s",
            bill.period,
            bill.charge,
            bill.usage_m3,
            bill.prev_reading,
            bill.curr_reading,
            bill.pay_date,
            bill.copy_date,
        )
    else:
        logging.warning("未解析到缴费记录")
    logging.info("--------------------------")


def _save_cache(snap) -> None:
    """无论 MQTT / REST / 不推送，都落盘供仪表盘读取。"""
    path = os.path.join(get_data_dir(), "wuzhong_gas_cache.json")
    data = {}
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
    except Exception as e:
        logging.warning("读取缓存失败: %s", e)
    data[snap.customer_guid] = snap.to_dict()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info("已写入缓存: %s", path)
    except Exception as e:
        logging.error("写入缓存失败: %s", e)


def run_once(fetcher: GasFetcher, updator) -> bool:
    try:
        logging.info("开始抓取燃气数据…")
        snap = fetcher.fetch()
        _log_snapshot(snap)
        _save_cache(snap)
        if updator is not None:
            logging.info("开始推送到 Home Assistant…")
            updator.update_snapshot(snap)
            logging.info("推送完成")
        else:
            logging.info("未配置推送目标，跳过 HA 推送")
        from ha_history import maybe_import_history

        maybe_import_history(snap)
        return True
    except Exception as e:
        logging.exception("本次抓取失败: %s", e)
        return False


def main():
    print("main.py 启动中…", flush=True)
    if "PYTHON_IN_DOCKER" not in os.environ:
        load_project_env()
    try:
        _load_addon_options()
    except Exception as e:
        print(f"读取 options.json 失败: {e}", flush=True)
        sys.exit(1)

    log_level = os.getenv("LOG_LEVEL", "INFO")
    logger_init(log_level)

    version = os.getenv("VERSION", "dev")
    logging.info("吴中燃气用气数据 v%s，仓库: %s", version, REPO_URL)
    logging.info("数据目录: %s", get_data_dir())

    try:
        fetcher = _build_fetcher()
    except Exception as e:
        logging.error("%s", e)
        sys.exit(1)

    updator = _build_updator()

    # Web 仪表盘（HA Ingress 侧栏）
    try:
        from web_dashboard import register, run_in_thread

        register(fetcher, updator, run_once)
        run_in_thread()
    except Exception:
        logging.error("启动 Web 仪表盘失败:\n%s", traceback.format_exc())

    job_time = os.getenv("JOB_START_TIME", "08:00")
    run_on_startup = _truthy(os.getenv("RUN_ON_STARTUP"), True)
    republish_minutes = int(os.getenv("REPUBLISH_INTERVAL_MINUTES", "30") or 30)

    delay = random.randint(-8, 8)
    parsed = datetime.strptime(job_time, "%H:%M") + timedelta(minutes=delay)
    scheduled = parsed.strftime("%H:%M")
    logging.info("每天 %s 定时抓取（配置 %s，抖动 %+d 分）", scheduled, job_time, delay)

    def job():
        run_once(fetcher, updator)

    schedule.every().day.at(scheduled).do(job)

    if republish_minutes > 0 and updator is not None and hasattr(updator, "republish"):
        schedule.every(republish_minutes).minutes.do(updator.republish)
        logging.info("每 %d 分钟从缓存重推 MQTT", republish_minutes)

    if run_on_startup:
        logging.info("启动立即抓取")
        job()
    else:
        logging.info("已关闭启动立即抓取（RUN_ON_STARTUP=false）")

    logging.info("进入定时循环，等待下次任务…")
    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
