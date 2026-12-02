# 吴中燃气用气数据

[![Docker Build](https://github.com/Poiig/wuzhong_gas/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Poiig/wuzhong_gas/actions/workflows/docker-publish.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

抓取苏州吴中燃气微信端（`wechat.szwzgas.com`）余额、阶梯、缴费记录与表底，推送到 Home Assistant。数据源为 HTML 页（`MyDetail.aspx` / `ResCopyChargeList.aspx`），仅需 `CustomerGuid`，无需微信登录 Cookie。

**不必使用 Docker**：可直接在 HA 的 `configuration.yaml` / packages 里用 `command_line` 抓取，见 [docs/HA_NATIVE.md](docs/HA_NATIVE.md)。

## 接入方式怎么选

| 方式 | 说明 | 文档 |
|------|------|------|
| **HA 原生配置** | 无额外容器；`command_line` + 标准库脚本 | [docs/HA_NATIVE.md](docs/HA_NATIVE.md) |
| **Docker Compose** | MQTT Discovery、缓存重推、可选能源历史导入 | 下文「Docker」 |
| **HA Add-on** | 设置页填 GUID，和 HA 一起管 | 下文「Add-on」 |

Home Assistant 推送（Docker / Add-on）默认优先 **MQTT Discovery**（填 `MQTT_HOST`），否则 REST；见 [docs/MQTT.md](docs/MQTT.md)。

镜像（`linux/amd64`、`linux/arm64`，push `master` / tag `v*` 自动构建）：

- GHCR：`ghcr.io/poiig/wuzhong_gas:latest`
- Docker Hub：`poiigzhao/wuzhong_gas:latest`

## 功能

- HTTP 拉取：个人信息（户号/地址/余额/阶梯/表号）、缴费记录（账期气量/气费/表底）
- HA 原生 `command_line` / 可选 `scrape`
- Docker / Add-on：MQTT Discovery 或 REST、定时抓取、缓存重推、可选历史导入

## 传感器（Docker / Add-on，`xxxx` = 户号后四位）

| 实体 | 说明 |
|------|------|
| `sensor.gas_balance_xxxx` | 燃气余额（元） |
| `sensor.last_gas_usage_xxxx` | 最近账期气量（m³） |
| `sensor.last_gas_charge_xxxx` | 最近账期气费（元） |
| `sensor.window_gas_usage_xxxx` | 近窗合计气量（m³） |
| `sensor.window_gas_charge_xxxx` | 近窗合计气费（元） |
| `sensor.gas_meter_reading_xxxx` | 燃气表读数 |
| `sensor.gas_step_stage_xxxx` | 当前阶梯（1/2/3） |

原生 `command_line` 实体名见 [docs/HA_NATIVE.md](docs/HA_NATIVE.md)（如 `sensor.wuzhong_gas_last_charge`）。

## 获取 CustomerGuid

`CustomerGuid` 属于个人隐私，只写入本地 `.env`、`/config/wuzhong_gas_guid.txt` 或 Add-on 配置，**不要提交到 Git**。

1. 手机微信打开「吴中燃气」→ 缴费记录 / 个人信息  
2. 从 URL 复制：

```text
.../ResCopyChargeList.aspx?CustomerGuid=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx&SearchType=
```

## 部署

### 方式一：HA 原生（无 Docker）

见 **[docs/HA_NATIVE.md](docs/HA_NATIVE.md)**。摘要：

```bash
# 拷到 HA /config
cp ha_config/scripts/szwzgas_fetch.py /config/scripts/
cp ha_config/packages/wuzhong_gas.yaml /config/packages/
echo '你的CustomerGuid' > /config/wuzhong_gas_guid.txt
# configuration.yaml 启用 packages 后重启
```

### 方式二：Docker Compose

```bash
cp example.env .env
# 编辑 WG_CUSTOMER_GUID；推荐 MQTT_HOST 或 HASS_URL+HASS_TOKEN
mkdir -p data
docker compose pull
docker compose up -d
docker compose logs -f
```

镜像备选：`poiigzhao/wuzhong_gas:latest`、`docker.1ms.run/poiigzhao/wuzhong_gas:latest`、`ghcr.nju.edu.cn/poiig/wuzhong_gas:latest`。

本地改代码：`docker compose build && docker compose up -d`。

### 方式三：Home Assistant Add-on

点击徽章会在你的 HA 里打开「添加仓库」对话框（需已配置 [My Home Assistant](https://my.home-assistant.io/)）：

[![打开 HA 并添加本 Add-on 仓库](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FPoiig%2Fwuzhong_gas)

仓库添加成功后，也可直接打开加载项页：

[![打开吴中燃气 Add-on](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=5be5dff4_ha_wuzhong_gas&repository_url=https%3A%2F%2Fgithub.com%2FPoiig%2Fwuzhong_gas)

手动步骤（徽章不可用时）：

1. `设置` → `加载项` → `加载项商店` → 右上角 `仓库`  
2. 添加：`https://github.com/Poiig/wuzhong_gas`  
3. 安装 **吴中燃气用气数据**  
4. 填写 `wg_customer_guid`  
5. 配置 `mqtt_host`（推荐）或 `hass_url` + `hass_token`  
6. 启动加载项  

改根目录 `scripts/` 后执行：

```bash
bash scripts/sync_addon.sh
```

### 方式四：本机 Python（调试 / 无容器常驻）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp example.env .env   # 填 GUID；勿提交 .env

python scripts/run_fetch_once.py
python scripts/run_fetch_once.py --push
python scripts/main.py
```

## 配置说明

完整注释见 [example.env](example.env)。

| 变量 | 必填 | 说明 |
|------|------|------|
| `WG_CUSTOMER_GUID` | 是（Docker/本机） | 微信端 URL 的 CustomerGuid |
| `WG_BASE_URL` | 否 | 默认吴中燃气 WebForm 根路径 |
| `MQTT_HOST` 等 | 推荐 | 填了即 MQTT Discovery |
| `HASS_URL` / `HASS_TOKEN` | 备选 | 未配 MQTT 时 REST；历史导入也要 |

## 隐私与提交

- 真实 GUID、openid、户号、地址、抓包文件 **禁止进仓库**
- `.env`、`ha_config/secrets.yaml`、`wuzhong_gas_guid.txt` 已在 `.gitignore`
- 提交前可自检：`git status` / `git diff --cached`，确认无上述文件

## 协议摘要

- 基址：`http://wechat.szwzgas.com/Template1/WebForm`
- `MyDetail.aspx?CustomerGuid=` → 户号 / 余额 / 阶梯 / 表号  
- `ResCopyChargeList.aspx?CustomerGuid=` → 缴费记录列表（HTML）

## License

Apache License 2.0
