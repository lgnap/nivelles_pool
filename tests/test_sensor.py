"""Tests of the sensor platform in a real Home Assistant.

Require `pytest-homeassistant-custom-component` (see requirements_dev.txt);
skipped otherwise, so that the schedule.py tests run without HA.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.const import STATE_UNAVAILABLE  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.nivelles_pool.const import BUNDLED_SCHEDULE, DOMAIN  # noqa: E402

TZ = ZoneInfo("Europe/Brussels")
MONDAY_0830 = datetime(2026, 12, 7, 8, 30, tzinfo=TZ)
FREE = "sensor.pool_free_lanes"
NEXT = "sensor.pool_next_slot"

# Monday 8am-12pm, last entry 11:30; C1 taken from 9am to 10am, nothing else.
SCHEDULE_OK = """
lanes: [C1, C2, C3]
zones: [Z1, Z2]
last_entry_minutes: 30
days:
  monday:
    opening: ["08:00", "12:00"]
    reservations:
      - {name: Club, start: "09:00", end: "10:00", lanes: [C1]}
"""


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def brussels(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("Europe/Brussels")
    freezer.move_to(MONDAY_0830)
    return freezer


def write(path: Path, content: str) -> None:
    """Write the file and force a different mtime (FS resolution)."""
    old = path.stat().st_mtime if path.exists() else 0
    path.write_text(content, encoding="utf-8")
    os.utime(path, (old + 10, old + 10))


async def install(hass: HomeAssistant, path: Path, name: str = "Pool", **options):
    """Create and set up a config entry; return it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=name,
        data={"name": name},
        options={
            "schedule": str(path),
            "member": False,
            "min_lanes": 1,
            "min_duration_minutes": 30,
            "horizon_days": 7,
            **options,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def next_minute(hass: HomeAssistant, freezer) -> None:
    freezer.tick(timedelta(minutes=1))
    # fire_all: freezegun also freezes time.time(), the helper would not see the
    # polling timer as due.
    async_fire_time_changed(hass, dt_util.utcnow(), fire_all=True)
    # HA polling runs as a background task: without this, the state is read too early.
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_states_and_attributes(hass: HomeAssistant, brussels, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_OK)
    await install(hass, path)

    free = hass.states.get(FREE)
    assert free.state == "3"
    assert free.attributes["unit_of_measurement"] == "lanes"
    assert free.attributes["open"] is True
    assert free.attributes["entry_allowed"] is True
    assert free.attributes["free_lanes"] == ["C1", "C2", "C3"]
    assert free.attributes["slot_end"] == "2026-12-07T09:00:00+01:00"
    assert free.attributes["last_entry"] == "2026-12-07T11:30:00+01:00"
    assert [f["start"] for f in free.attributes["today_schedule"]] == [
        "08:00", "09:00", "10:00"
    ]

    next_ = hass.states.get(NEXT)
    assert next_.attributes["device_class"] == "timestamp"
    # C2-C3 free all morning: window ongoing since opening.
    assert dt_util.parse_datetime(next_.state) == datetime(2026, 12, 7, 8, 0, tzinfo=TZ)
    assert next_.attributes["ongoing"] is True
    assert next_.attributes["end"] == "2026-12-07T12:00:00+01:00"


async def test_min_lanes_and_member(hass: HomeAssistant, brussels, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_OK)
    await install(hass, path, name="Member", min_lanes=3, min_duration_minutes=45, member=True)

    # 3 lanes together: 8am-9am leaves only 30 min, hence after the club 9am-10am.
    next_ = hass.states.get("sensor.member_next_slot")
    assert dt_util.parse_datetime(next_.state) == datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
    assert next_.attributes["ongoing"] is False
    assert next_.attributes["member"] is True
    assert hass.states.get("sensor.member_free_lanes").attributes["member"] is True


async def test_closed(hass: HomeAssistant, brussels, tmp_path: Path):
    brussels.move_to(datetime(2026, 12, 8, 9, 0, tzinfo=TZ))  # Tuesday: not in the schedule
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_OK)
    await install(hass, path)

    free = hass.states.get(FREE)
    assert free.state == "0"
    assert free.attributes["open"] is False
    assert free.attributes["entry_allowed"] is False
    # Next slot: the following Monday (default horizon of 7 days).
    next_ = hass.states.get(NEXT)
    assert dt_util.parse_datetime(next_.state) == datetime(2026, 12, 14, 8, 0, tzinfo=TZ)


async def test_missing_file_then_created(hass: HomeAssistant, brussels, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    entry = await install(hass, path)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.states.get(FREE) is None

    write(path, SCHEDULE_OK)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(FREE).state == "3"
    assert hass.states.get(NEXT).state != STATE_UNAVAILABLE


async def test_invalid_yaml_at_startup(hass: HomeAssistant, brussels, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    write(path, "lanes: [C1\n")
    entry = await install(hass, path)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    write(path, SCHEDULE_OK)
    # The setup retry is a timer: fire it.
    brussels.tick(timedelta(minutes=2))
    async_fire_time_changed(hass, dt_util.utcnow(), fire_all=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(FREE).state == "3"


async def test_broken_yaml_keeps_previous_version(
    hass: HomeAssistant, brussels, tmp_path: Path
):
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_OK)
    await install(hass, path)

    write(path, "days: not a list\n")
    brussels.move_to(datetime(2026, 12, 7, 9, 30, tzinfo=TZ))
    await next_minute(hass, brussels)
    # Previous schedule still in use: C1 taken by the club.
    assert hass.states.get(FREE).state == "2"

    write(path, SCHEDULE_OK.replace("[C1]", "[C1, C2]"))
    await next_minute(hass, brussels)
    assert hass.states.get(FREE).state == "1"


async def test_file_deleted(hass: HomeAssistant, brussels, tmp_path: Path):
    path = tmp_path / "schedule.yaml"
    write(path, SCHEDULE_OK)
    await install(hass, path)

    path.unlink()
    await next_minute(hass, brussels)
    assert hass.states.get(FREE).state == STATE_UNAVAILABLE

    write(path, SCHEDULE_OK)
    await next_minute(hass, brussels)
    assert hass.states.get(FREE).state == "3"


async def test_bundled_schedule(hass: HomeAssistant, brussels):
    assert BUNDLED_SCHEDULE.is_file()
    entry = await install(hass, "")  # empty = bundled
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(FREE) is not None
    assert hass.states.get(NEXT).state != STATE_UNAVAILABLE
