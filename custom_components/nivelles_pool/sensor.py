"""Sensors: free lanes right now + next worthwhile slot."""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import (
    PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util import dt as dt_util, slugify

from .schedule import Schedule, ScheduleError, Slot

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=1)

CONF_SCHEDULE = "schedule"
CONF_MIN_LANES = "min_lanes"
CONF_MIN_DURATION = "min_duration"
CONF_HORIZON = "horizon_days"
CONF_MEMBER = "member"

PLATFORM_SCHEMA = SENSOR_PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_NAME, default="Pool"): cv.string,
        vol.Optional(CONF_SCHEDULE, default="nivelles_pool_schedule.yaml"): cv.string,
        vol.Optional(CONF_MIN_LANES, default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional(CONF_MIN_DURATION, default=timedelta(minutes=30)): cv.time_period,
        vol.Optional(CONF_HORIZON, default=7): vol.All(vol.Coerce(int), vol.Range(min=0, max=31)),
        vol.Optional(CONF_MEMBER, default=False): cv.boolean,
    }
)


class ScheduleSource:
    """Reloads the YAML as soon as it changes: no need to restart HA.

    Called from the executor (blocking I/O), shared between the sensors.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        self._mtime: float | None = None
        self._schedule: Schedule | None = None
        self._lock = threading.Lock()

    def get(self) -> Schedule:
        with self._lock:
            try:
                mtime = os.stat(self.path).st_mtime
            except OSError as err:
                raise ScheduleError(f"Schedule not found: {self.path} ({err})") from err
            if mtime != self._mtime:
                self._mtime = mtime  # a single attempt per version of the file
                try:
                    self._schedule = Schedule.load(self.path)
                    _LOGGER.info("Schedule loaded from %s", self.path)
                except ScheduleError as err:
                    if self._schedule is None:
                        raise
                    _LOGGER.error("%s — the previous version stays in use", err)
            if self._schedule is None:
                raise ScheduleError(f"Invalid schedule: {self.path} (see the logs)")
            return self._schedule


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    source = ScheduleSource(hass.config.path(config[CONF_SCHEDULE]))
    try:
        await hass.async_add_executor_job(source.get)
    except ScheduleError as err:
        # The entities are created anyway (unavailable): fixing the file is
        # enough, they come back at the next minute.
        _LOGGER.error("%s", err)

    name = config[CONF_NAME]
    member = config[CONF_MEMBER]
    async_add_entities(
        [
            FreeLanesSensor(source, name, member),
            NextSlotSensor(
                source,
                name,
                member,
                config[CONF_MIN_LANES],
                config[CONF_MIN_DURATION],
                config[CONF_HORIZON],
            ),
        ],
        update_before_add=True,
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


class _PoolSensor(SensorEntity):
    _attr_icon = "mdi:pool"

    def __init__(
        self, source: ScheduleSource, name: str, member: bool, suffix: str, label: str
    ) -> None:
        self._source = source
        self._member = member
        self._attr_name = f"{name} {label}"
        self._attr_unique_id = f"nivelles_pool_{slugify(name)}_{suffix}"

    def update(self) -> None:  # run in the executor by HA
        try:
            schedule = self._source.get()
        except ScheduleError as err:
            if self._attr_available:
                _LOGGER.error("%s", err)
            self._attr_available = False
            return
        self._attr_available = True
        self._compute(schedule, dt_util.now())

    def _compute(self, schedule: Schedule, now: datetime) -> None:
        raise NotImplementedError


class FreeLanesSensor(_PoolSensor):
    """Number of entirely free lanes right now (0 if closed)."""

    _attr_native_unit_of_measurement = "lanes"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, source: ScheduleSource, name: str, member: bool) -> None:
        super().__init__(source, name, member, "free_lanes", "free lanes")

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
    _attr_icon = "mdi:swim"

    def __init__(
        self,
        source: ScheduleSource,
        name: str,
        member: bool,
        min_lanes: int,
        min_duration: timedelta,
        horizon: int,
    ) -> None:
        super().__init__(source, name, member, "next_slot", "next slot")
        self._min_lanes = min_lanes
        self._min_duration = min_duration
        self._horizon = horizon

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
