"""单次抓取（调试用）：打印摘要，可选推送 HA。"""
from __future__ import annotations

import json
import logging
import os
import sys

from const import load_project_env
from main import _build_fetcher, _build_updator, logger_init


def main():
    if "PYTHON_IN_DOCKER" not in os.environ:
        load_project_env()
    logger_init(os.getenv("LOG_LEVEL", "INFO"))
    fetcher = _build_fetcher()
    snap = fetcher.fetch()
    print(json.dumps(snap.to_dict(), ensure_ascii=False, indent=2))
    if "--push" in sys.argv:
        updator = _build_updator()
        if updator is None:
            logging.error("未配置推送目标")
            sys.exit(2)
        updator.update_snapshot(snap)
        logging.info("已推送")


if __name__ == "__main__":
    main()
