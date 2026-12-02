# MQTT Discovery 使用指南

通过 MQTT Discovery 将吴中燃气数据推送到 Home Assistant，实体自动创建，无需手写 template。

## 配置

### 1. Home Assistant MQTT 集成

设置 → 设备与服务 → 添加集成 → MQTT。

### 2. `.env` 示例

```env
ENABLE_HA_PUSH=true

MQTT_HOST=192.168.1.100
MQTT_PORT=1883
MQTT_USERNAME=your_mqtt_user
MQTT_PASSWORD=your_mqtt_password

MQTT_CLIENT_ID=ha_wuzhong_gas
MQTT_TOPIC_PREFIX=homeassistant
MQTT_DEVICE_ID=ha_wuzhong_gas
MQTT_DEVICE_NAME=吴中燃气用气数据
```

> 填了 `MQTT_HOST` 即走 MQTT；此时当前值不会再用 `HASS_URL` / `HASS_TOKEN`。历史导入仍需要后者。

### 3. 推送优先级

1. 配置了 `MQTT_HOST` → MQTT Discovery  
2. 否则若配置了 `HASS_URL` + `HASS_TOKEN` → REST API  
3. 都没有 → 只抓取、写本地缓存

## Topic 约定

- Discovery：`{MQTT_TOPIC_PREFIX}/sensor/{object_id}/config`
- State：`{MQTT_TOPIC_PREFIX}/sensor/{object_id}/state`
- Attributes：`{MQTT_TOPIC_PREFIX}/sensor/{object_id}/attributes`

`object_id` 形如 `gas_balance_2033`（户号后四位）。

## 实体一览

`xxxx` = 户号后四位。

| 实体 | 说明 |
|------|------|
| `sensor.gas_balance_xxxx` | 燃气余额（元） |
| `sensor.last_gas_usage_xxxx` | 最近账期气量（m³） |
| `sensor.last_gas_charge_xxxx` | 最近账期气费（元） |
| `sensor.total_gas_usage_xxxx` | 汇总气量（已拉取账单之和，m³） |
| `sensor.total_gas_charge_xxxx` | 汇总气费（已拉取账单之和，元） |
| `sensor.year_avg_gas_usage_xxxx` | 今年月均气量（按抄表日摊算，跨年按天切开，m³） |
| `sensor.year_avg_gas_charge_xxxx` | 今年月均气费（同上，元） |
| `sensor.gas_meter_reading_xxxx` | 燃气表读数 |
| `sensor.gas_step_stage_xxxx` | 当前阶梯（1/2/3） |

## 设备

每个户号对应一个 HA 设备：

- 名称：`地址（后四位）` 或 `吴中燃气-{后四位}`
- 制造商：Wuzhong Gas
- 型号：吴中燃气用气数据
