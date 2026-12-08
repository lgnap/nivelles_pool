"""Coordinator: loads the schedule and refreshes it every minute."""
from __future__ import annotations

import logging
import os
import threading
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import BUNDLED_SCHEDULE, CONF_SCHEDULE, DOMAIN, UPDATE_INTERVAL
from .schedule import Schedule, ScheduleError

if TYPE_CHECKING:
    from . import NivellesPoolConfigEntry

_LOGGER = logging.getLogger(__name__)


def resolve_schedule_path(hass: HomeAssistant, value: str) -> str:
    """Empty = bundled file; otherwise relative to the HA config dir or absolute."""
    value = (value or "").strip()
    if not value:
        return str(BUNDLED_SCHEDULE)
    return hass.config.path(value)  # absolute paths are returned unchanged


class ScheduleSource:
    """Reloads the YAML as soon as it changes: no need to restart HA.

    Called from the executor (blocking I/O).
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


class NivellesPoolCoordinator(DataUpdateCoordinator[Schedule]):
    """Shares the parsed schedule between the entities of an entry."""

    config_entry: NivellesPoolConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NivellesPoolConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.source = ScheduleSource(
            resolve_schedule_path(hass, entry.options.get(CONF_SCHEDULE, ""))
        )

    async def _async_update_data(self) -> Schedule:
        try:
            return await self.hass.async_add_executor_job(self.source.get)
        except ScheduleError as err:
            raise UpdateFailed(str(err)) from err
