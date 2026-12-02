# 吴中燃气用气数据

[![Docker Build](https://github.com/Poiig/wuzhong_gas/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Poiig/wuzhong_gas/actions/workflows/docker-publish.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

从苏州吴中燃气微信端拉取余额、阶梯、缴费记录和表底，同步到 Home Assistant。

数据来自两个 HTML 页面，**只需要 `CustomerGuid`**，不必微信登录 Cookie：

- `MyDetail.aspx` — 户号、地址、余额、阶梯、表号
- `ResCopyChargeList.aspx` — 缴费记录（气量 / 气费 / 表底）

---

## 选哪种接入方式？

| 方式 | 适合谁 | 说明 |
|------|--------|------|
| [HA Add-on](#方式-a--home-assistant-add-on) | 已有 HA OS / Supervised | 设置页填 GUID，和 HA 一起管理 |
| [HA 原生配置](#方式-b--ha-原生配置无-docker) | 不想多跑容器 | `command_line` + 标准库脚本 |
| [Docker Compose](#方式-c--docker-compose) | 独立主机 / NAS | MQTT Discovery、缓存重推、可选历史导入 |
| [本机 Python](#方式-d--本机-python) | 调试 | 单次抓取或常驻定时 |

Docker / Add-on 推送到 HA 时：

1. 填了 `MQTT_HOST` → **MQTT Discovery**（推荐）
2. 否则填了 `HASS_URL` + `HASS_TOKEN` → REST
3. 都没有 → 只抓取、写本地缓存

详见 [docs/MQTT.md](docs/MQTT.md)。

**镜像**（`linux/amd64`、`linux/arm64`）：

| 注册表 | 地址 |
|--------|------|
| GHCR | `ghcr.io/poiig/wuzhong_gas:latest` |
| Docker Hub | `poiigzhao/wuzhong_gas:latest` |
| 国内加速（示例） | `docker.1ms.run/poiigzhao/wuzhong_gas:latest` |

---

## 功能一览

- 拉取个人信息：户号、地址、余额、当前阶梯、表号 / 表类型
- 拉取缴费记录：各账期气量、气费、上下期表底、抄表日
- 推送到 Home Assistant（MQTT 或 REST）
- 定时抓取 + 缓存重推（MQTT Broker / HA 重启后可恢复实体）
- 可选：首次把表底写入 HA 能源统计

---

## Home Assistant 实体

Docker / Add-on 模式下，`xxxx` 为**户号后四位**。

| 实体 ID | 含义 | 单位 |
|---------|------|------|
| `sensor.gas_balance_xxxx` | 账户余额 | CNY |
| `sensor.last_gas_usage_xxxx` | 最近账期气量 | m³ |
| `sensor.last_gas_charge_xxxx` | 最近账期气费 | CNY |
| `sensor.total_gas_usage_xxxx` | 汇总气量（已拉取账单之和） | m³ |
| `sensor.total_gas_charge_xxxx` | 汇总气费（已拉取账单之和） | CNY |
| `sensor.year_avg_gas_usage_xxxx` | 今年月均气量（按抄表日摊算，跨年账期按天切开） | m³ |
| `sensor.year_avg_gas_charge_xxxx` | 今年月均气费（同上） | CNY |
| `sensor.gas_meter_reading_xxxx` | 燃气表读数 | m³ |
| `sensor.gas_step_stage_xxxx` | 当前阶梯（1 / 2 / 3） | — |

HA 原生 `command_line` 的实体名不同（如 `sensor.wuzhong_gas_last_charge`），见 [docs/HA_NATIVE.md](docs/HA_NATIVE.md)。

---

## 获取 CustomerGuid

这是唯一必填的账号钥匙，**当隐私保管**，不要写进 Git、截图外传或贴到 Issue。

1. 手机微信打开「吴中燃气」
2. 进入 **缴费记录** 或 **个人信息**
3. 用 Charles / 微信调试复制页面 URL，取出 `CustomerGuid=` 后面的值

示例（GUID 请换成你自己的）：

```text
http://wechat.szwzgas.com/Template1/WebForm/ResCopyChargeList.aspx
  ?CustomerGuid=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
  &SearchType=
```

存放位置按接入方式选择其一：

| 方式 | 写到哪里 |
|------|----------|
| Docker / 本机 Python | 项目根目录 `.env` 里的 `WG_CUSTOMER_GUID` |
| HA Add-on | 加载项选项 `wg_customer_guid` |
| HA 原生 command_line | `/config/wuzhong_gas_guid.txt`（一行 GUID） |

---

## 部署

### 方式 A — Home Assistant Add-on

需要本机已配置 [My Home Assistant](https://my.home-assistant.io/)。

**1. 添加仓库**（点徽章会打开 HA「添加仓库」对话框）：

[![添加 Add-on 仓库](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FPoiig%2Fwuzhong_gas)

**2. 打开加载项页**（仓库添加成功后再点）：

[![打开吴中燃气 Add-on](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=5be5dff4_ha_wuzhong_gas&repository_url=https%3A%2F%2Fgithub.com%2FPoiig%2Fwuzhong_gas)

**3. 安装并配置**

| 选项 | 说明 |
|------|------|
| `wg_customer_guid` | 必填，见上一节 |
| `mqtt_host` | 推荐；填了走 MQTT Discovery |
| `hass_url` / `hass_token` | 未配 MQTT 时用 REST；历史导入也需要 |
| `import_ha_history` | 是否首次导入表底到能源统计 |

装好后启动加载项，然后：

安装/启动后会自动打开侧栏入口 **「吴中燃气」**（版本 ≥ `1.3.0`）。点进去就是仪表盘（多维报表 / 标签筛选 / 账单 / 立即抓取）。

若侧栏仍没有：确认版本 ≥ `1.3.0` 并已启动；也可在加载项详情页手动打开「在侧边栏中显示」。

变更记录见 [CHANGELOG.md](CHANGELOG.md)；协作约定见 [AGENTS.md](AGENTS.md)。

日志页会输出抓取摘要（户号、余额、最近气费气量等）。

徽章打不开时，手动路径：

1. `设置` → `加载项` → `加载项商店` → 右上角 `仓库`
2. 添加：`https://github.com/Poiig/wuzhong_gas`
3. 安装 **吴中燃气用气数据**，按上表填写后启动

本地改了仓库里的 `scripts/` 后，发布 Add-on 前执行：

```bash
bash scripts/sync_addon.sh
```

---

### 方式 B — HA 原生配置（无 Docker）

完整步骤见 **[docs/HA_NATIVE.md](docs/HA_NATIVE.md)**。

摘要：

```bash
# 1. 拷贝脚本与 package
cp ha_config/scripts/szwzgas_fetch.py /config/scripts/
cp ha_config/packages/wuzhong_gas.yaml /config/packages/

# 2. 写入 GUID（勿提交该文件）
echo 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx' > /config/wuzhong_gas_guid.txt
```

在 `configuration.yaml` 启用 packages：

```yaml
homeassistant:
  packages: !include_dir_named packages
```

然后：开发者工具 → YAML → 检查配置 → 重启。

---

### 方式 C — Docker Compose

```bash
cp example.env .env
# 编辑 .env：至少填写 WG_CUSTOMER_GUID
# 推荐再填 MQTT_HOST（及用户名密码）；或 HASS_URL + HASS_TOKEN

mkdir -p data
docker compose pull
docker compose up -d
docker compose logs -f
```

默认镜像：`ghcr.io/poiig/wuzhong_gas:latest`。

若 GHCR 拉取 403，把该 package 设为 Public，或改用：

```yaml
image: poiigzhao/wuzhong_gas:latest
# 或
image: docker.1ms.run/poiigzhao/wuzhong_gas:latest
```

本地改代码调试：

```bash
docker compose build
docker compose up -d
```

---

### 方式 D — 本机 Python

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp example.env .env
# 编辑 WG_CUSTOMER_GUID 等；.env 不要提交

python scripts/run_fetch_once.py          # 只抓取，打印 JSON
python scripts/run_fetch_once.py --push   # 抓取并推送 HA
python scripts/main.py                    # 常驻定时
```

---

## 配置说明

变量完整注释见 [example.env](example.env)。  
复制为 `.env` 后填写；**不要把 `.env` 提交进 Git**。

### 账号（必填）

| 变量 | 说明 |
|------|------|
| `WG_CUSTOMER_GUID` | 微信端 URL 中的 `CustomerGuid` |

Add-on 对应选项名为 `wg_customer_guid`。

### HTTP（一般不用改）

| 变量 | 默认 | 说明 |
|------|------|------|
| `WG_BASE_URL` | `http://wechat.szwzgas.com/Template1/WebForm` | WebForm 根路径 |

### 调度

| 变量 | 默认 | 说明 |
|------|------|------|
| `JOB_START_TIME` | `08:00` | 每天定时抓取（本地时区，建议 `Asia/Shanghai`） |
| `RUN_ON_STARTUP` | `true` | 进程启动后是否立刻抓一次 |
| `REPUBLISH_INTERVAL_MINUTES` | `30` | 从本地缓存重推 MQTT 的间隔；`0` 关闭 |
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |

### Home Assistant 推送

| 变量 | 说明 |
|------|------|
| `ENABLE_HA_PUSH` | 是否推送到 HA；`false` 则只抓取写缓存 |
| `MQTT_HOST` | Broker 地址。**填了即走 MQTT Discovery** |
| `MQTT_PORT` | 默认 `1883` |
| `MQTT_USERNAME` / `MQTT_PASSWORD` | Broker 认证，无认证可留空 |
| `MQTT_CLIENT_ID` | 客户端 ID 前缀（运行时会加随机后缀） |
| `MQTT_TOPIC_PREFIX` | Discovery 前缀，HA 默认 `homeassistant` |
| `MQTT_DEVICE_ID` / `MQTT_DEVICE_NAME` | 设备标识与显示名 |

未配置 `MQTT_HOST` 时，可用 REST：

| 变量 | 说明 |
|------|------|
| `HASS_URL` | HA 根地址，如 `http://homeassistant:8123/` |
| `HASS_TOKEN` | 长期访问令牌 |

### 能源历史导入（可选）

即使当前值走 MQTT，导入历史仍需要 REST 凭据。

| 变量 | 默认 | 说明 |
|------|------|------|
| `IMPORT_HA_HISTORY` | `true` | `true` = 仅第一次；`force` = 强制重导；`false` = 关闭 |
| `HA_TZ_OFFSET_HOURS` | `8` | 写入统计时使用的时区偏移 |
| `HASS_URL` / `HASS_TOKEN` | — | 导入历史时必填 |

---

## 隐私

请勿把下列内容提交到 Git 或贴到公开地方：

- 真实 `CustomerGuid`
- 户号、地址、抓包文件（`.chls` 等）
- 本地 `.env`、`/config/wuzhong_gas_guid.txt`、`ha_config/secrets.yaml`

上述路径已写入 `.gitignore`。提交前建议：

```bash
git status
git diff --cached
```

确认没有隐私文件后再 push。

---

## 协议摘要

基址：

```text
http://wechat.szwzgas.com/Template1/WebForm
```

| 路径 | 作用 |
|------|------|
| `MyDetail.aspx?CustomerGuid=` | 户号 / 余额 / 阶梯 / 表号 |
| `ResCopyChargeList.aspx?CustomerGuid=` | 缴费记录列表（HTML） |

账单多为双月更新，定时不必打太勤（例如每天一次即可）。

---

## License

Apache License 2.0
