"""Tests of the schedule module (without Home Assistant)."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components" / "nivelles_pool"))

from schedule import Schedule, ScheduleError, SourceInfo  # noqa: E402

TZ = ZoneInfo("Europe/Brussels")
WEDNESDAY = date(2026, 12, 9)
THURSDAY = date(2026, 12, 10)


def dt(d: date, h: int, m: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


@pytest.fixture(scope="module")
def real() -> Schedule:
    return Schedule.load(str(ROOT / "custom_components" / "nivelles_pool" / "schedule.yaml"))


def mini(**day) -> Schedule:
    base = {"opening": ["08:00", "12:00"], "reservations": []}
    base.update(day)
    return Schedule.from_dict(
        {"lanes": ["C1", "C2", "C3"], "zones": ["Z1", "Z2"], "days": {"monday": base}}
    )


# ------------------------------------------------------------------ parsing
@pytest.mark.parametrize("h", ["14:30", "14h30", 870])  # 870 = 14:30 sexagesimal YAML 1.1
def test_time_formats(h):
    p = mini(reservations=[{"start": h, "end": "15:00"}], opening=["08:00", "16:00"])
    assert p.days[0].reservations[0].start.strftime("%H:%M") == "14:30"


def test_unknown_lane():
    with pytest.raises(ScheduleError, match="unknown"):
        mini(reservations=[{"start": "09:00", "end": "10:00", "lanes": ["C9"]}])


def test_end_before_start():
    with pytest.raises(ScheduleError, match="before"):
        mini(reservations=[{"start": "10:00", "end": "09:00"}])


def test_real_schedule_valid(real):
    assert len(real.days) == 7
    assert real.last_entry == timedelta(minutes=45)


# -------------------------------------------------------------- computation
def test_partial_vs_free():
    p = mini(reservations=[{"start": "09:00", "end": "10:00", "lanes": ["C1"], "zones": ["Z1"]},
                           {"start": "09:00", "end": "10:00", "lanes": ["C2"]}])
    c = p.current(dt(date(2026, 12, 7), 9, 30))
    assert c.free == ("C3",) and c.partial == ("C1",)


def test_valid_from():
    p = mini(reservations=[{"start": "09:00", "end": "10:00", "valid_from": "2026-12-14"}])
    assert len(p.current(dt(date(2026, 12, 7), 9, 30)).free) == 3
    assert len(p.current(dt(date(2026, 12, 14), 9, 30)).free) == 0


def test_real_wednesday(real):
    summary = [(f"{c.start:%H:%M}", f"{c.end:%H:%M}", len(c.free)) for c in real.windows(WEDNESDAY, TZ)]
    assert ("13:30", "14:30", 6) in summary
    assert ("18:30", "20:00", 2) in summary
    assert ("08:30", "12:30", 0) in summary


def test_holiday_closed(real):
    assert real.windows(date(2026, 12, 25), TZ) == []
    assert real.current(dt(date(2026, 12, 25), 10)) is None


def test_member_thursday(real):
    assert real.current(dt(THURSDAY, 7, 30)) is None
    assert len(real.current(dt(THURSDAY, 7, 30), member=True).free) == 6
    assert real.next_window(dt(THURSDAY, 6), 4, timedelta(minutes=30)).start == dt(THURSDAY, 8)
    assert real.next_window(dt(THURSDAY, 6), 4, timedelta(minutes=30), member=True).start == dt(THURSDAY, 7)


def test_last_entry(real):
    # Wednesday 20:50: after the last entry (20:45) -> nothing before Thursday
    c = real.next_window(dt(WEDNESDAY, 20, 50), 4, timedelta(minutes=10))
    assert c.start.date() == THURSDAY


def test_next_window_same_lanes(real):
    c = real.next_window(dt(WEDNESDAY, 12, 45), 3, timedelta(minutes=60))
    # 12:30 C1-C3 (aquagym C4-C6), 13:30 all free, 14:30 C2-C5 -> C1 lost, we stop
    assert c.start == dt(WEDNESDAY, 12, 30) and c.end == dt(WEDNESDAY, 14, 30)
    assert c.free == ("C1", "C2", "C3")


def test_next_window_ongoing_keeps_start(real):
    c = real.next_window(dt(WEDNESDAY, 13, 50), 6, timedelta(minutes=20))
    assert c.start == dt(WEDNESDAY, 13, 30)


def test_source_parsed():
    s = Schedule.from_dict(
        {
            "lanes": ["C1"],
            "source": {"url": "https://x/a.pdf", "etag": '"abc"', "unknown": 1},
        }
    )
    assert s.source == SourceInfo("https://x/a.pdf", '"abc"', None)


def test_source_absent_or_empty():
    assert Schedule.from_dict({"lanes": ["C1"]}).source is None
    assert Schedule.from_dict({"lanes": ["C1"], "source": {}}).source is None
    with pytest.raises(ScheduleError):
        Schedule.from_dict({"lanes": ["C1"], "source": "x"})


def test_bundled_source(real):
    assert real.source.url.endswith("/Planning_occupation_couloir_09_2026.pdf")
    assert real.source.etag == '"6a91314e-47474"'
    assert real.source.last_modified == "Fri, 28 Aug 2026 06:57:18 GMT"
