#!/usr/bin/env python3
"""本地预览仪表盘：用 data/ 缓存作模拟数据，不连 MQTT / 不真抓取。

用法（仓库根目录）:
  .venv/bin/python scripts/preview_dashboard.py
  # 浏览器打开 http://127.0.0.1:8099/
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT.parent)

# 确保读项目 data/，而不是 Docker /data
os.environ.pop("PYTHON_IN_DOCKER", None)
os.environ.setdefault("WEB_DASHBOARD", "true")
os.environ.setdefault("WEB_DASHBOARD_PORT", "8099")
os.environ.setdefault("VERSION", "preview")
os.environ.setdefault("JOB_START_TIME", "08:00")
os.environ.setdefault("MQTT_HOST", "10.10.10.35")

from const import get_data_dir  # noqa: E402
from web_dashboard import register, run_in_thread  # noqa: E402


def _mock_run_once(_fetcher, _updator) -> bool:
    """模拟抓取：稍等后成功，页面可看「抓取中 → 成功」状态。"""
    time.sleep(0.8)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cache = Path(get_data_dir()) / "wuzhong_gas_cache.json"
    if not cache.is_file():
        logging.error("缺少模拟缓存: %s", cache)
        sys.exit(1)
    register(None, None, _mock_run_once)
    run_in_thread()
    port = os.environ["WEB_DASHBOARD_PORT"]
    print(f"预览已启动: http://127.0.0.1:{port}/")
    print(f"数据来源: {cache}")
    print("Ctrl+C 结束；本次不会提交 git。")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
