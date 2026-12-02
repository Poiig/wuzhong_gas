# 吴中燃气用气数据

将吴中燃气微信端余额、气量、气费、表底同步到 Home Assistant。

## 配置

见 `config.yaml`。推荐填写 `mqtt_host` 使用 MQTT Discovery；否则配置 `hass_url` + `hass_token`。

必填：`wg_customer_guid`（微信缴费记录 URL 里的 `CustomerGuid`，仅填 Add-on，勿进仓库）。

可选：`import_ha_history`（需 `hass_url` + `hass_token`）把表底写入能源统计。

## 不想装 Add-on？

- HA 原生 `command_line`（标准库即可）：[docs/HA_NATIVE.md](../../docs/HA_NATIVE.md)
- Docker Compose：见仓库根 README
