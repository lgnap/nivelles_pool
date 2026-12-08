"""Base entity shared by the platforms of an entry."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NivellesPoolConfigEntry
from .const import CONF_MEMBER, DEFAULT_MEMBER, DOMAIN
from .coordinator import NivellesPoolCoordinator


class NivellesPoolEntity(CoordinatorEntity[NivellesPoolCoordinator]):
    """Entity of the pool device (one device per config entry)."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: NivellesPoolCoordinator,
        entry: NivellesPoolConfigEntry,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Sports Nivelles",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def member(self) -> bool:
        """Member mode, read live from the options (toggled by the switch)."""
        return self._entry.options.get(CONF_MEMBER, DEFAULT_MEMBER)
