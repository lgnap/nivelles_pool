"""Sensors: free lanes right now + next worthwhile slot."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import NivellesPoolConfigEntry
from .const import (
    CONF_HORIZON,
    CONF_MEMBER,
    CONF_MIN_DURATION,
    CONF_MIN_LANES,
    DEFAULT_HORIZON,
    DEFAULT_MEMBER,
    DEFAULT_MIN_DURATION,
    DEFAULT_MIN_LANES,
    DOMAIN,
)
from .coordinator import NivellesPoolCoordinator
from .schedule import Schedule, Slot


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NivellesPoolConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [FreeLanesSensor(coordinator, entry), NextSlotSensor(coordinator, entry)]
    )


def _summary(c: Slot) -> dict[str, Any]:
    return {
        "start": f"{c.start:%H:%M}",
        "end": f"{c.end:%H:%M}",
        "free": len(c.free),
        "lanes": list(c.free),
        "partial": list(c.partial),
        "activities": list(c.activities),
    }


class _PoolSensor(CoordinatorEntity[NivellesPoolCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: NivellesPoolCoordinator,
        entry: NivellesPoolConfigEntry,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self._member: bool = entry.options.get(CONF_MEMBER, DEFAULT_MEMBER)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Sports Nivelles",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._refresh()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._refresh()
        super()._handle_coordinator_update()

    def _refresh(self) -> None:
        if self.coordinator.data is not None:
            self._compute(self.coordinator.data, dt_util.now())

    def _compute(self, schedule: Schedule, now: datetime) -> None:
        raise NotImplementedError


class FreeLanesSensor(_PoolSensor):
    """Number of entirely free lanes right now (0 if closed)."""

    _attr_native_unit_of_measurement = "lanes"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: NivellesPoolCoordinator, entry: NivellesPoolConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "free_lanes")

    def _compute(self, schedule: Schedule, now: datetime) -> None:
        tz = now.tzinfo
        c = schedule.current(now, self._member)
        hours = schedule.hours(now.date(), tz, self._member)
        self._attr_native_value = len(c.free) if c else 0
        self._attr_extra_state_attributes = {
            "member": self._member,
            "open": c is not None,
            "entry_allowed": c is not None and hours is not None and now <= hours[1],
            "opening": hours[0].isoformat() if hours else None,
            "last_entry": hours[1].isoformat() if hours else None,
            "closing": hours[2].isoformat() if hours else None,
            "free_lanes": list(c.free) if c else [],
            "partial_lanes": list(c.partial) if c else [],
            "activities": list(c.activities) if c else [],
            "slot_end": c.end.isoformat() if c else None,
            "today_schedule": [
                _summary(f) for f in schedule.windows(now.date(), tz, self._member)
            ],
        }


class NextSlotSensor(_PoolSensor):
    """Start of the next slot with at least N free lanes."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self, coordinator: NivellesPoolCoordinator, entry: NivellesPoolConfigEntry
    ) -> None:
        self._min_lanes: int = entry.options.get(CONF_MIN_LANES, DEFAULT_MIN_LANES)
        self._min_duration = timedelta(
            minutes=entry.options.get(CONF_MIN_DURATION, DEFAULT_MIN_DURATION)
        )
        self._horizon: int = entry.options.get(CONF_HORIZON, DEFAULT_HORIZON)
        super().__init__(coordinator, entry, "next_slot")

    def _compute(self, schedule: Schedule, now: datetime) -> None:
        c = schedule.next_window(
            now, self._min_lanes, self._min_duration, self._horizon, self._member
        )
        attrs: dict[str, Any] = {
            "member": self._member,
            "min_lanes": self._min_lanes,
            "min_duration_minutes": int(self._min_duration.total_seconds() // 60),
        }
        if c is None:
            self._attr_native_value = None
        else:
            self._attr_native_value = c.start
            attrs |= {
                "end": c.end.isoformat(),
                "duration_minutes": int(c.duration.total_seconds() // 60),
                "ongoing": c.start <= now,
                "lane_count": len(c.free),
                "free_lanes": list(c.free),
                "activities": list(c.activities),
            }
        self._attr_extra_state_attributes = attrs
