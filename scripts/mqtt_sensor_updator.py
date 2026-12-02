"""把 GasSnapshot 推成 HA MQTT 传感器，并落本地缓存便于重推。"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Optional

from const import *
from fetcher import GasSnapshot
from mqtt_discovery import MQTTDiscoveryClient


class MQTTSensorUpdator:
    def __init__(self):
        self.mqtt_client = MQTTDiscoveryClient()

    def _postfix(self, snap: GasSnapshot) -> str:
        return f"_{snap.entity_key()[-4:]}"

    def _publish(
        self,
        base: str,
        postfix: str,
        state,
        unit: str,
        device_class: str,
        state_class: str,
        user_id: str,
        user_name: str = "",
        icon: str = None,
        attributes: dict = None,
    ) -> bool:
        if not self.mqtt_client.mqtt_host:
            return False
        entity_id = base + postfix
        label = SENSOR_LABELS.get(base, base)
        self.mqtt_client.publish_sensor_discovery(
            entity_id=entity_id,
            name=label,
            unit=unit,
            device_class=device_class,
            state_class=state_class,
            user_id=user_id,
            user_name=user_name,
            icon=icon,
            attributes=attributes,
        )
        ok = self.mqtt_client.publish_sensor_state(entity_id, state, attributes)
        if ok:
            logging.info("%s 【%s】 = %s %s", label, entity_id, state, unit or "")
        return ok

    def _purge_legacy_entities(self, postfix: str) -> None:
        """清掉更名后残留的「近窗」实体（MQTT retain 不会自己消失）。"""
        for base in ("sensor.window_gas_usage", "sensor.window_gas_charge"):
            self.mqtt_client.clear_sensor_discovery(base + postfix)

    def update_snapshot(self, snap: GasSnapshot) -> None:
        self._save_cache(snap)
        postfix = self._postfix(snap)
        self._purge_legacy_entities(postfix)
        user_id = snap.entity_key()
        name = snap.address or snap.customer_id or ""
        bill = snap.latest_bill
        attrs_common = {
            "customer_guid": snap.customer_guid,
            "customer_id": snap.customer_id,
            "address": snap.address,
            "meter": snap.meter,
            "meter_type": snap.meter_type,
            "fetched_at": snap.fetched_at,
        }

        if snap.balance is not None:
            self._publish(
                BALANCE_SENSOR_NAME,
                postfix,
                snap.balance,
                BALANCE_UNIT,
                "monetary",
                "measurement",
                user_id,
                name,
                icon="mdi:cash",
                attributes={
                    **attrs_common,
                    "last_copy_time": snap.last_copy_time,
                    "deduct_volume": snap.deduct_volume,
                    "supplement_volume": snap.supplement_volume,
                },
            )

        if bill:
            bill_attrs = {
                **attrs_common,
                "period": bill.period,
                "pay_date": bill.pay_date,
                "copy_date": bill.copy_date,
                "prev_reading": bill.prev_reading,
                "curr_reading": bill.curr_reading,
            }
            self._publish(
                LAST_USAGE_SENSOR_NAME,
                postfix,
                bill.usage_m3,
                USAGE_UNIT,
                None,
                "total",
                user_id,
                name,
                icon="mdi:fire",
                attributes=bill_attrs,
            )
            self._publish(
                LAST_CHARGE_SENSOR_NAME,
                postfix,
                bill.charge,
                BALANCE_UNIT,
                "monetary",
                "total",
                user_id,
                name,
                icon="mdi:currency-cny",
                attributes=bill_attrs,
            )
            reading = bill.curr_reading
            if snap.detail_reading is not None:
                # 个人信息页读数通常更新到最近抄表
                reading = max(float(snap.detail_reading), float(bill.curr_reading))
            self._publish(
                METER_READING_SENSOR_NAME,
                postfix,
                reading,
                USAGE_UNIT,
                "gas",
                "total_increasing",
                user_id,
                name,
                icon="mdi:gauge",
                attributes=bill_attrs,
            )

        self._publish(
            TOTAL_USAGE_SENSOR_NAME,
            postfix,
            snap.total_usage,
            USAGE_UNIT,
            None,
            "total",
            user_id,
            name,
            icon="mdi:chart-bar",
            attributes={
                **attrs_common,
                "periods": [b.period for b in snap.bills],
                "period_count": len(snap.bills),
                "note": "已拉取全部账单气量之和",
            },
        )
        self._publish(
            TOTAL_CHARGE_SENSOR_NAME,
            postfix,
            snap.total_charge,
            BALANCE_UNIT,
            "monetary",
            "total",
            user_id,
            name,
            icon="mdi:chart-bar",
            attributes={
                **attrs_common,
                "periods": [b.period for b in snap.bills],
                "period_count": len(snap.bills),
                "note": "已拉取全部账单气费之和",
            },
        )

        avg_u, avg_c, avg_n, avg_y = snap.year_averages()
        if avg_u is not None:
            year_attrs = {
                **attrs_common,
                "year": avg_y,
                "month_count": avg_n,
                "note": f"{avg_y} 年按抄表日摊算（跨年账期按天切开）/{avg_n} 月",
            }
            self._publish(
                YEAR_AVG_USAGE_SENSOR_NAME,
                postfix,
                avg_u,
                USAGE_UNIT,
                None,
                "measurement",
                user_id,
                name,
                icon="mdi:chart-timeline-variant",
                attributes=year_attrs,
            )
            self._publish(
                YEAR_AVG_CHARGE_SENSOR_NAME,
                postfix,
                avg_c,
                BALANCE_UNIT,
                "monetary",
                "measurement",
                user_id,
                name,
                icon="mdi:chart-timeline-variant",
                attributes=year_attrs,
            )

        if snap.step_name:
            self._publish(
                STEP_STAGE_SENSOR_NAME,
                postfix,
                snap.step_stage(),
                None,
                None,
                "measurement",
                user_id,
                name,
                icon="mdi:numeric",
                attributes={**attrs_common, "step_name": snap.step_name},
            )

    def _cache_path(self) -> str:
        return os.path.join(get_data_dir(), "wuzhong_gas_cache.json")

    def _save_cache(self, snap: GasSnapshot) -> None:
        path = self._cache_path()
        data = {}
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
        except Exception as e:
            logging.warning("读取缓存失败: %s", e)
        data[snap.customer_guid] = snap.to_dict()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logging.error("写入缓存失败: %s", e)

    def republish(self) -> bool:
        """从缓存重推（不重新抓网）。"""
        path = self._cache_path()
        if not os.path.exists(path):
            logging.info("无缓存，跳过重推")
            return False
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logging.error("加载缓存失败: %s", e)
            return False

        from fetcher import ChargeRow, GasSnapshot

        for guid, entry in data.items():
            bills = [ChargeRow(**{k: v for k, v in b.items() if k in ChargeRow.__dataclass_fields__}) for b in entry.get("bills") or []]
            snap = GasSnapshot(
                customer_guid=entry.get("customer_guid") or guid,
                customer_id=entry.get("customer_id") or "",
                address=entry.get("address") or "",
                balance=entry.get("balance"),
                meter=entry.get("meter") or "",
                meter_type=entry.get("meter_type") or "",
                last_copy_time=entry.get("last_copy_time") or "",
                detail_reading=entry.get("detail_reading"),
                deduct_volume=entry.get("deduct_volume"),
                supplement_volume=entry.get("supplement_volume"),
                step_name=entry.get("step_name") or "",
                bills=bills,
                fetched_at=entry.get("fetched_at") or datetime.now().isoformat(timespec="seconds"),
            )
            self.update_snapshot(snap)
        logging.info("缓存重推完成，户数=%d", len(data))
        return True
