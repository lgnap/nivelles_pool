"""Tests of the config flow and options flow."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.nivelles_pool.const import DOMAIN  # noqa: E402

SCHEDULE = """
lanes: [C1, C2, C3]
zones: [Z1]
days:
  monday:
    opening: ["08:00", "12:00"]
    reservations: []
"""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def user_input(**over):
    return {
        "name": "Pool",
        "schedule": "",
        "member": False,
        "min_lanes": 1,
        "min_duration_minutes": 30,
        "horizon_days": 7,
        **over,
    }


async def start(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result


async def test_user_flow_bundled_schedule(hass: HomeAssistant):
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input()
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Pool"
    assert result["data"] == {"name": "Pool"}
    assert result["options"] == {
        "schedule": "",
        "member": False,
        "min_lanes": 1,
        "min_duration_minutes": 30,
        "horizon_days": 7,
    }
    await hass.async_block_till_done()
    assert hass.states.get("sensor.pool_free_lanes") is not None


async def test_user_flow_invalid_then_fixed(hass: HomeAssistant, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input(name="Mine", schedule=str(path), min_lanes=2)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_schedule"}

    path.write_text(SCHEDULE, encoding="utf-8")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input(name="Mine", schedule=str(path), min_lanes=2)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Mine"
    assert result["options"]["schedule"] == str(path)
    assert result["options"]["min_lanes"] == 2


async def test_multiple_entries(hass: HomeAssistant):
    for name, member in (("Pool", False), ("Pool member", True)):
        result = await start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input(name=name, member=member)
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2
    assert hass.states.get("sensor.pool_member_free_lanes") is not None


async def test_options_flow_reloads(hass: HomeAssistant, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    path.write_text(SCHEDULE, encoding="utf-8")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Pool",
        data={"name": "Pool"},
        options={
            "schedule": str(path),
            "member": False,
            "min_lanes": 1,
            "min_duration_minutes": 30,
            "horizon_days": 7,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.pool_next_slot").attributes["min_lanes"] == 1

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    # Invalid path: error, entry untouched.
    bad = {k: v for k, v in user_input(schedule=str(tmp_path / "nope.yaml")).items() if k != "name"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], bad)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_schedule"}

    good = {k: v for k, v in user_input(schedule=str(path), min_lanes=3).items() if k != "name"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.options["min_lanes"] == 3
    assert hass.states.get("sensor.pool_next_slot").attributes["min_lanes"] == 3
