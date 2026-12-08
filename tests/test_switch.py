"""Tests of the member switch (hot toggle, no reload)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.const import STATE_OFF, STATE_ON  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import device_registry as dr  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402

from custom_components.nivelles_pool import coordinator as coordinator_module  # noqa: E402
from custom_components.nivelles_pool.const import DOMAIN  # noqa: E402

from test_sensor import FREE, NEXT, brussels, install, write  # noqa: E402,F401

SWITCH = "switch.pool_member_hours"
TZ = ZoneInfo("Europe/Brussels")

# Monday: public 9am-12pm, members from 7am. At 7:30 only members can swim.
SCHEDULE_MEMBER = """
lanes: [C1, C2, C3]
zones: [Z1, Z2]
last_entry_minutes: 30
days:
  monday:
    opening: ["09:00", "12:00"]
    member_opening: "07:00"
"""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def _setup(hass, brussels, tmp_path: Path, **options):
    brussels.move_to(datetime(2026, 12, 7, 7, 30, tzinfo=TZ))
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_MEMBER)
    return await install(hass, path, **options)


async def test_switch_exists_and_reflects_option(hass: HomeAssistant, brussels, tmp_path):
    entry = await _setup(hass, brussels, tmp_path)
    state = hass.states.get(SWITCH)
    assert state.state == STATE_OFF

    ent = er.async_get(hass).async_get(SWITCH)
    assert ent.unique_id == f"{entry.entry_id}_member"
    assert ent.entity_category is er.EntityCategory.CONFIG
    device = dr.async_get(hass).async_get(ent.device_id)
    assert device.name == "Pool"
    # Same device as the sensors.
    assert er.async_get(hass).async_get(FREE).device_id == ent.device_id


async def test_switch_initially_on(hass: HomeAssistant, brussels, tmp_path):
    await _setup(hass, brussels, tmp_path, member=True)
    assert hass.states.get(SWITCH).state == STATE_ON
    assert hass.states.get(FREE).state == "3"


async def test_toggle_without_reload(hass: HomeAssistant, brussels, tmp_path):
    entry = await _setup(hass, brussels, tmp_path)
    coordinator = entry.runtime_data

    free = hass.states.get(FREE)
    assert free.state == "0"
    assert free.attributes["open"] is False
    assert free.attributes["member"] is False

    with patch.object(
        coordinator_module.NivellesPoolCoordinator,
        "__init__",
        side_effect=AssertionError("entry reloaded"),
    ):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": SWITCH}, blocking=True
        )
        await hass.async_block_till_done()

        assert entry.options["member"] is True
        assert entry.state is ConfigEntryState.LOADED
        assert entry.runtime_data is coordinator
        assert hass.states.get(SWITCH).state == STATE_ON
        free = hass.states.get(FREE)
        assert free.state == "3"
        assert free.attributes["open"] is True
        assert free.attributes["member"] is True
        assert hass.states.get(NEXT).attributes["member"] is True

        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": SWITCH}, blocking=True
        )
        await hass.async_block_till_done()

    assert entry.options["member"] is False
    assert entry.runtime_data is coordinator
    assert hass.states.get(SWITCH).state == STATE_OFF
    free = hass.states.get(FREE)
    assert free.state == "0"
    assert free.attributes["open"] is False
    assert free.attributes["member"] is False
    assert hass.states.get(NEXT).attributes["member"] is False


async def test_options_flow_member_reloads_and_switch_follows(
    hass: HomeAssistant, brussels, tmp_path
):
    entry = await _setup(hass, brussels, tmp_path)
    coordinator = entry.runtime_data

    result = await hass.config_entries.options.async_init(entry.entry_id)
    user = {
        "schedule": entry.options["schedule"],
        "member": True,
        "min_lanes": 1,
        "min_duration_minutes": 30,
        "horizon_days": 7,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], user)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not coordinator  # reloaded
    assert hass.states.get(SWITCH).state == STATE_ON
    assert hass.states.get(FREE).state == "3"
