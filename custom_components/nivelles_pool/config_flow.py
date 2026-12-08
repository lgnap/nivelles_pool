"""Config flow and options flow."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import (
    CONF_HORIZON,
    CONF_MEMBER,
    CONF_MIN_DURATION,
    CONF_MIN_LANES,
    CONF_SCHEDULE,
    DEFAULT_HORIZON,
    DEFAULT_MEMBER,
    DEFAULT_MIN_DURATION,
    DEFAULT_MIN_LANES,
    DEFAULT_NAME,
    DEFAULT_SCHEDULE,
    DOMAIN,
)
from .coordinator import resolve_schedule_path
from .schedule import Schedule, ScheduleError


def _options_schema(values: dict[str, Any]) -> dict[Any, Any]:
    """Schema of the fields shared by the config flow and the options flow."""
    return {
        vol.Optional(
            CONF_SCHEDULE, default=values.get(CONF_SCHEDULE, DEFAULT_SCHEDULE)
        ): TextSelector(),
        vol.Required(
            CONF_MEMBER, default=values.get(CONF_MEMBER, DEFAULT_MEMBER)
        ): BooleanSelector(),
        vol.Required(
            CONF_MIN_LANES, default=values.get(CONF_MIN_LANES, DEFAULT_MIN_LANES)
        ): NumberSelector(
            NumberSelectorConfig(min=1, max=6, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required(
            CONF_MIN_DURATION,
            default=values.get(CONF_MIN_DURATION, DEFAULT_MIN_DURATION),
        ): NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=240,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="min",
            )
        ),
        vol.Required(
            CONF_HORIZON, default=values.get(CONF_HORIZON, DEFAULT_HORIZON)
        ): NumberSelector(
            NumberSelectorConfig(min=0, max=31, step=1, mode=NumberSelectorMode.BOX)
        ),
    }


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    """Options as stored: ints for the numbers, stripped schedule path."""
    return {
        CONF_SCHEDULE: (user_input.get(CONF_SCHEDULE) or "").strip(),
        CONF_MEMBER: bool(user_input[CONF_MEMBER]),
        CONF_MIN_LANES: int(user_input[CONF_MIN_LANES]),
        CONF_MIN_DURATION: int(user_input[CONF_MIN_DURATION]),
        CONF_HORIZON: int(user_input[CONF_HORIZON]),
    }


async def _validate_schedule(hass: HomeAssistant, value: str) -> bool:
    path = resolve_schedule_path(hass, value)
    try:
        await hass.async_add_executor_job(Schedule.load, path)
    except ScheduleError:
        return False
    return True


class NivellesPoolConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> NivellesPoolOptionsFlow:
        return NivellesPoolOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        values: dict[str, Any] = dict(user_input or {})
        if user_input is not None:
            options = _clean(user_input)
            if await _validate_schedule(self.hass, options[CONF_SCHEDULE]):
                name = user_input[CONF_NAME].strip()
                return self.async_create_entry(
                    title=name, data={CONF_NAME: name}, options=options
                )
            errors["base"] = "invalid_schedule"

        schema = {
            vol.Required(CONF_NAME, default=values.get(CONF_NAME, DEFAULT_NAME)): str,
            **_options_schema(values),
        }
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(schema), errors=errors
        )


class NivellesPoolOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        values: dict[str, Any] = dict(self.config_entry.options)
        if user_input is not None:
            values = dict(user_input)
            options = _clean(user_input)
            if await _validate_schedule(self.hass, options[CONF_SCHEDULE]):
                return self.async_create_entry(data=options)
            errors["base"] = "invalid_schedule"
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_options_schema(values)),
            errors=errors,
        )
