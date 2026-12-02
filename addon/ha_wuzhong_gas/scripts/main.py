"""吴中燃气定时抓取入口：MQTT Discovery 优先，其次 REST。"""
from __future__ import annotations

import json
import logging
import os
import random
import sys
import time
from datetime import datetime, timedelta

import schedule

from client import WuzhongGasClient
from const import REPO_URL, get_data_dir, load_project_env
from fetcher import GasFetcher


def logger_init(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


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


def run_once(fetcher: GasFetcher, updator) -> bool:
    try:
        snap = fetcher.fetch()
        if updator is not None:
            updator.update_snapshot(snap)
        from ha_history import maybe_import_history

        maybe_import_history(snap)
        return True
    except Exception as e:
        logging.exception("本次抓取失败: %s", e)
        return False


def main():
    if "PYTHON_IN_DOCKER" not in os.environ:
        load_project_env()
    try:
        _load_addon_options()
    except Exception as e:
        logging.error("读取 options.json 失败: %s", e)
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

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    main()
