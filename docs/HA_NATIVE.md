# Home Assistant 原生配置（不依赖 Docker）

适合不想跑容器、只想在 HA 里定时拉燃气数据的场景。数据源是微信端 HTML 页，**只需 CustomerGuid**。

## 方式 A：`command_line` + 标准库脚本（推荐）

能拿到：最近气费、气量、表底、余额、阶梯名等。

### 1. 拷贝脚本

把仓库里的文件拷到 HA 配置目录：

```text
ha_config/scripts/szwzgas_fetch.py  →  /config/scripts/szwzgas_fetch.py
ha_config/packages/wuzhong_gas.yaml →  /config/packages/wuzhong_gas.yaml
```

### 2. 写入 GUID（隐私，勿进 Git）

```bash
echo 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx' > /config/wuzhong_gas_guid.txt
```

或在 HA 运行环境里设环境变量 `WG_CUSTOMER_GUID`（Add-on/容器场景）。

### 3. 启用 packages

`configuration.yaml`：

```yaml
homeassistant:
  packages: !include_dir_named packages
```

### 4. 检查并重启

开发者工具 → YAML 配置 → 检查配置 → 重启。

### 实体

| 实体 | 说明 |
|------|------|
| `sensor.wuzhong_gas_last_charge` | 最近账期气费（元），attributes 含 volume/reading/… |
| `sensor.wuzhong_gas_last_usage` | 最近账期气量 |
| `sensor.wuzhong_gas_meter_reading` | 表底 |
| `sensor.wuzhong_gas_balance` | 余额 |

默认每 6 小时抓一次（`scan_interval: 21600`）。账单通常双月更新，不必打太勤。

### 本机先验证脚本

```bash
echo '你的GUID' > /tmp/wuzhong_gas_guid.txt
WG_CUSTOMER_GUID=$(cat /tmp/wuzhong_gas_guid.txt) python3 ha_config/scripts/szwzgas_fetch.py
```

应输出一行 JSON。

## 方式 B：内置 `scrape`（仅余额/阶梯）

见 [ha_config/scrape_example.yaml](../ha_config/scrape_example.yaml)。  
缴费列表 HTML 结构较绕，完整账单仍用方式 A。

`resource` 里的 GUID 请用本地 secrets，例如：

```yaml
# secrets.yaml（勿提交）
szwzgas_mydetail_url: "http://wechat.szwzgas.com/Template1/WebForm/MyDetail.aspx?CustomerGuid=真实GUID"
```

```yaml
scrape:
  - resource: !secret szwzgas_mydetail_url
    ...
```

## 和 Docker / Add-on 怎么选

| 方式 | 优点 | 缺点 |
|------|------|------|
| 原生 `command_line` | 零额外容器 | 无 MQTT Discovery 设备树；历史导入需另配 |
| Docker Compose | MQTT Discovery、缓存重推、能源历史导入 | 要跑一个容器 |
| HA Add-on | 设置页填 GUID，和 HA 同机管理 | 需添加仓库并安装加载项 |

三者互不强制；同一户号不要用两套同时狂刷接口。

## 隐私

- `CustomerGuid`、`wuzhong_gas_guid.txt`、`secrets.yaml` **禁止提交仓库**
- 仓库 `example.env` / 文档只用占位符
