#!/usr/bin/env bash
set -euo pipefail

CONFIG_PATH=/data/options.json

json_get() {
  python3 - "$1" "$2" <<'PY'
import json
import sys
from pathlib import Path

key = sys.argv[1]
default = sys.argv[2]
path = Path("/data/options.json")
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    data = {}
value = data.get(key, default)
if isinstance(value, bool):
    print("true" if value else "false")
elif value is None:
    print("")
else:
    print(value)
PY
}

if [[ ! -f "${CONFIG_PATH}" ]]; then
  echo "Add-on options not found at ${CONFIG_PATH}" >&2
  exit 1
fi

export PYTHON_IN_DOCKER="PYTHON_IN_DOCKER"
export PYTHONUNBUFFERED=1
export PYTHONPATH="/app/scripts:${PYTHONPATH:-}"
export WG_CUSTOMER_GUID="$(json_get wg_customer_guid "")"
export WG_BASE_URL="$(json_get wg_base_url "http://wechat.szwzgas.com/Template1/WebForm")"
export ENABLE_HA_PUSH="$(json_get enable_ha_push true)"
export HASS_URL="$(json_get hass_url http://homeassistant:8123/)"
export HASS_TOKEN="$(json_get hass_token "")"
export MQTT_HOST="$(json_get mqtt_host "")"
export MQTT_PORT="$(json_get mqtt_port 1883)"
export MQTT_USERNAME="$(json_get mqtt_username "")"
export MQTT_PASSWORD="$(json_get mqtt_password "")"
export MQTT_CLIENT_ID="$(json_get mqtt_client_id ha_wuzhong_gas)"
export MQTT_TOPIC_PREFIX="$(json_get mqtt_topic_prefix homeassistant)"
export MQTT_DEVICE_ID="$(json_get mqtt_device_id ha_wuzhong_gas)"
export MQTT_DEVICE_NAME="$(json_get mqtt_device_name "吴中燃气用气数据")"
export JOB_START_TIME="$(json_get job_start_time 08:00)"
export REPUBLISH_INTERVAL_MINUTES="$(json_get republish_interval_minutes 30)"
export RUN_ON_STARTUP="$(json_get run_on_startup true)"
export IMPORT_HA_HISTORY="$(json_get import_ha_history true)"
export WEB_DASHBOARD="$(json_get web_dashboard true)"
export WEB_DASHBOARD_PORT="$(json_get web_dashboard_port 8099)"
export LOG_LEVEL="$(json_get log_level INFO)"

echo "========================================="
echo " 吴中燃气用气数据 Add-on"
echo "========================================="
echo "CustomerGuid: ${WG_CUSTOMER_GUID:0:8}..."
if [[ -n "${MQTT_HOST}" ]]; then
  echo "推送方式: MQTT Discovery (${MQTT_HOST}:${MQTT_PORT})"
else
  echo "推送方式: REST API (${HASS_URL})"
fi
echo "定时: ${JOB_START_TIME}  启动即抓: ${RUN_ON_STARTUP}"
echo "仪表盘: ${WEB_DASHBOARD}  port=${WEB_DASHBOARD_PORT}"
echo "========================================="

cd /app
echo "启动 Python 主程序…"
exec python3 -u /app/scripts/main.py
