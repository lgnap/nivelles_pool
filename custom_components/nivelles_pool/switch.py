"""Switch: member opening hours, toggled without reloading the entry."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NivellesPoolConfigEntry
from .const import CONF_MEMBER
from .coordinator import NivellesPoolCoordinator
from .entity import NivellesPoolEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NivellesPoolConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([MemberSwitch(entry.runtime_data, entry)])


class MemberSwitch(NivellesPoolEntity, SwitchEntity):
    """Member mode. The source of truth stays `entry.options["member"]`."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: NivellesPoolCoordinator, entry: NivellesPoolConfigEntry
    ) -> None:
        super().__init__(coordinator, entry, "member")

    @property
    def is_on(self) -> bool:
        return self.member

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set(False)

    def _set(self, value: bool) -> None:
        # Not the options flow: no automatic reload, the entry stays loaded.
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_MEMBER: value}
        )
        # Every entity of the entry (sensors included) recomputes right away.
        self.coordinator.async_update_listeners()
