"""MQTT Discovery：向 Home Assistant 自动创建/更新传感器实体。"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Optional

import paho.mqtt.client as mqtt


class MQTTDiscoveryClient:
    def __init__(self):
        self.mqtt_host = os.getenv("MQTT_HOST", "").strip()
        self.mqtt_port = int(os.getenv("MQTT_PORT", "1883"))
        self.mqtt_username = os.getenv("MQTT_USERNAME", "").strip()
        self.mqtt_password = os.getenv("MQTT_PASSWORD", "").strip()
        base_id = os.getenv("MQTT_CLIENT_ID", "ha_wuzhong_gas").strip() or "ha_wuzhong_gas"
        self.mqtt_client_id = f"{base_id}_{uuid.uuid4().hex[:8]}"
        self.mqtt_topic_prefix = os.getenv("MQTT_TOPIC_PREFIX", "homeassistant").strip()
        self.device_id = os.getenv("MQTT_DEVICE_ID", "ha_wuzhong_gas").strip()
        self.device_name = os.getenv("MQTT_DEVICE_NAME", "吴中燃气用气数据").strip()

        self.client: Optional[mqtt.Client] = None
        self.connected = False
        self._discovered_entities: set[str] = set()

        if not self.mqtt_host:
            logging.info("MQTT_HOST 未配置，MQTT 功能已禁用")
            return
        self._init_client()

    def _init_client(self):
        try:
            self.client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=self.mqtt_client_id,
            )
            self.client.on_connect = self._on_connect
            self.client.on_disconnect = self._on_disconnect
            if self.mqtt_username and self.mqtt_password:
                self.client.username_pw_set(self.mqtt_username, self.mqtt_password)
            self.client.reconnect_delay_set(min_delay=1, max_delay=30)
            self.client.connect(self.mqtt_host, self.mqtt_port, 60)
            self.client.loop_start()
            logging.info("正在连接 MQTT Broker: %s:%s", self.mqtt_host, self.mqtt_port)
            for _ in range(100):
                if self.connected:
                    break
                time.sleep(0.1)
            if not self.connected:
                logging.warning("MQTT 连接尚未建立，后续将在就绪后发送")
        except Exception as e:
            logging.error("MQTT 客户端初始化失败: %s", e)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = True
        logging.info("MQTT 连接成功 (reason_code: %s)", reason_code)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        if reason_code != 0:
            logging.warning("MQTT 意外断开 (reason_code: %s)，将自动重连", reason_code)

    def _get_device_info(self, user_id: str, user_name: str = "") -> dict:
        name = (user_name or "").strip()
        if name and name != user_id:
            display_name = f"{name}（{user_id[-4:]}）"
        else:
            display_name = f"吴中燃气-{user_id[-4:]}"
        return {
            "identifiers": [f"{self.device_id}_{user_id}"],
            "name": display_name,
            "model": "吴中燃气用气数据",
            "manufacturer": "Wuzhong Gas",
            "sw_version": os.getenv("VERSION", "latest"),
        }

    def _get_sensor_config(
        self,
        entity_id: str,
        name: str,
        unit: str,
        device_class: str,
        state_class: str,
        user_id: str,
        user_name: str = "",
        icon: str = None,
        attributes: dict = None,
    ) -> dict:
        object_id = entity_id.replace("sensor.", "")
        config = {
            "name": name,
            "unique_id": entity_id,
            "object_id": object_id,
            "default_entity_id": entity_id,
            "state_topic": f"{self.mqtt_topic_prefix}/sensor/{object_id}/state",
            "device": self._get_device_info(user_id, user_name),
        }
        if unit:
            config["unit_of_measurement"] = unit
        if device_class:
            config["device_class"] = device_class
        if state_class:
            config["state_class"] = state_class
        if icon:
            config["icon"] = icon
        if attributes:
            config["json_attributes_topic"] = (
                f"{self.mqtt_topic_prefix}/sensor/{object_id}/attributes"
            )
        return config

    def publish_sensor_discovery(
        self,
        entity_id: str,
        name: str,
        unit: str,
        device_class: str,
        state_class: str,
        user_id: str,
        user_name: str = "",
        icon: str = None,
        attributes: dict = None,
    ) -> bool:
        if not self.client or not self.connected:
            logging.warning("MQTT 未连接，跳过发现配置: %s", entity_id)
            return False
        if entity_id in self._discovered_entities:
            return True
        try:
            config = self._get_sensor_config(
                entity_id, name, unit, device_class, state_class, user_id, user_name, icon, attributes
            )
            object_id = entity_id.replace("sensor.", "")
            topic = f"{self.mqtt_topic_prefix}/sensor/{object_id}/config"
            self.client.publish(topic, json.dumps(config, ensure_ascii=False), retain=True)
            self._discovered_entities.add(entity_id)
            logging.info("已发布 MQTT 发现配置: %s", entity_id)
            return True
        except Exception as e:
            logging.error("发布发现配置失败 %s: %s", entity_id, e)
            return False

    def publish_sensor_state(self, entity_id: str, state, attributes: dict = None) -> bool:
        if not self.client or not self.connected:
            logging.warning("MQTT 未连接，跳过状态: %s", entity_id)
            return False
        try:
            object_id = entity_id.replace("sensor.", "")
            self.client.publish(
                f"{self.mqtt_topic_prefix}/sensor/{object_id}/state",
                str(state),
                retain=True,
            )
            if attributes:
                self.client.publish(
                    f"{self.mqtt_topic_prefix}/sensor/{object_id}/attributes",
                    json.dumps(attributes, ensure_ascii=False),
                    retain=True,
                )
            return True
        except Exception as e:
            logging.error("发布状态失败 %s: %s", entity_id, e)
            return False

    def clear_sensor_discovery(self, entity_id: str) -> bool:
        """发布空 retain，让 HA 卸掉已废弃的 MQTT Discovery 实体。"""
        if not self.client or not self.connected:
            return False
        try:
            object_id = entity_id.replace("sensor.", "")
            prefix = f"{self.mqtt_topic_prefix}/sensor/{object_id}"
            for suffix in ("config", "state", "attributes"):
                self.client.publish(f"{prefix}/{suffix}", "", retain=True)
            self._discovered_entities.discard(entity_id)
            logging.info("已清理废弃 MQTT 实体: %s", entity_id)
            return True
        except Exception as e:
            logging.error("清理 MQTT 实体失败 %s: %s", entity_id, e)
            return False

    def disconnect(self):
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            logging.info("MQTT 连接已断开")
