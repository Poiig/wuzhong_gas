"""常量与路径：传感器实体名、单位与数据目录。"""
import os

DEFAULT_BASE_URL = "http://wechat.szwzgas.com/Template1/WebForm"
REPO_URL = "https://github.com/Poiig/wuzhong_gas"
API_PATH = "/api/states/"

BALANCE_SENSOR_NAME = "sensor.gas_balance"
LAST_USAGE_SENSOR_NAME = "sensor.last_gas_usage"
LAST_CHARGE_SENSOR_NAME = "sensor.last_gas_charge"
TOTAL_USAGE_SENSOR_NAME = "sensor.total_gas_usage"
TOTAL_CHARGE_SENSOR_NAME = "sensor.total_gas_charge"
YEAR_AVG_USAGE_SENSOR_NAME = "sensor.year_avg_gas_usage"
YEAR_AVG_CHARGE_SENSOR_NAME = "sensor.year_avg_gas_charge"
METER_READING_SENSOR_NAME = "sensor.gas_meter_reading"
STEP_STAGE_SENSOR_NAME = "sensor.gas_step_stage"

BALANCE_UNIT = "CNY"
USAGE_UNIT = "m³"

SENSOR_LABELS = {
    BALANCE_SENSOR_NAME: "燃气余额",
    LAST_USAGE_SENSOR_NAME: "最近账期气量",
    LAST_CHARGE_SENSOR_NAME: "最近账期气费",
    TOTAL_USAGE_SENSOR_NAME: "汇总气量",
    TOTAL_CHARGE_SENSOR_NAME: "汇总气费",
    YEAR_AVG_USAGE_SENSOR_NAME: "今年月均气量",
    YEAR_AVG_CHARGE_SENSOR_NAME: "今年月均气费",
    METER_READING_SENSOR_NAME: "燃气表读数",
    STEP_STAGE_SENSOR_NAME: "当前阶梯阶段",
}


def get_data_dir() -> str:
    """Docker / Add-on 用 /data，本地用项目 data/。"""
    if "PYTHON_IN_DOCKER" in os.environ:
        data_dir = "/data"
    else:
        data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def load_project_env() -> None:
    """加载项目根 .env（cwd 可能在 scripts/）。"""
    if "PYTHON_IN_DOCKER" in os.environ:
        return
    import dotenv

    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    dotenv.load_dotenv(env_path, verbose=True, override=True)
