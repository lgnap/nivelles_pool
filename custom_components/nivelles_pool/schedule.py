"""Lane occupancy schedule of a swimming pool.

Standalone module (no Home Assistant dependency, only PyYAML): it reads a YAML
file describing the reservations and computes, for any instant, the lanes that
are entirely free.

Check a transcription from the command line:
    python3 schedule.py schedule.yaml [YYYY-MM-DD] [--member]
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any, Iterable

import yaml

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_RE_TIME = re.compile(r"^\s*(\d{1,2})\s*[:hH]\s*(\d{2})?\s*$")


class ScheduleError(ValueError):
    """Invalid schedule file."""


def _time(value: Any, ctx: str) -> time:
    """Accept "14:30", "14h30", "8h" and unquoted 14:30.

    PyYAML (YAML 1.1) reads an unquoted 14:30 as a sexagesimal integer (870).
    """
    if isinstance(value, int) and not isinstance(value, bool):
        h, m = divmod(value, 60)
    else:
        match = _RE_TIME.match(str(value))
        if not match:
            raise ScheduleError(f"{ctx}: invalid time {value!r} (expected 14:30 or 14h30)")
        h, m = int(match[1]), int(match[2] or 0)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ScheduleError(f"{ctx}: time out of range {value!r}")
    return time(h, m)


def _date(value: Any, ctx: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as err:
        raise ScheduleError(f"{ctx}: invalid date {value!r} (expected YYYY-MM-DD)") from err


def _names(value: Any, known: tuple[str, ...], kind: str, ctx: str) -> frozenset[str]:
    """List of lanes/zones; missing = all."""
    if value is None:
        return frozenset(known)
    elements = [value] if isinstance(value, str) else list(value)
    unknown = [str(e) for e in elements if str(e) not in known]
    if unknown:
        raise ScheduleError(f"{ctx}: unknown {kind}(s) {unknown}, known: {list(known)}")
    return frozenset(str(e) for e in elements)


@dataclass(frozen=True)
class Reservation:
    name: str
    start: time
    end: time
    lanes: frozenset[str]
    zones: frozenset[str] | None  # None = whole length of the lane
    valid_from: date | None = None
    valid_until: date | None = None

    def active(self, day: date) -> bool:
        return (self.valid_from is None or day >= self.valid_from) and (
            self.valid_until is None or day <= self.valid_until
        )


@dataclass(frozen=True)
class Day:
    opening: time
    closing: time
    reservations: tuple[Reservation, ...]
    member_opening: time | None = None  # early opening reserved for members

    def start(self, member: bool) -> time:
        if member and self.member_opening is not None:
            return self.member_opening
        return self.opening


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime
    free: tuple[str, ...]  # lanes with no reservation at all
    partial: tuple[str, ...]  # lanes where only some zones are taken
    activities: tuple[str, ...]  # names of the active reservations

    @property
    def duration(self) -> timedelta:
        return self.end - self.start


@dataclass(frozen=True)
class SourceInfo:
    """Where the schedule was generated from (all optional)."""

    url: str | None = None
    etag: str | None = None
    last_modified: str | None = None


@dataclass(frozen=True, eq=False)
class Schedule:
    lanes: tuple[str, ...]
    zones: tuple[str, ...]
    days: dict[int, Day]
    closures: frozenset[date]
    last_entry: timedelta = timedelta(0)  # no pool access X min before closing
    source: SourceInfo | None = None  # the published PDF this file was built from

    # ------------------------------------------------------------------ parse
    @classmethod
    def load(cls, path: str) -> Schedule:
        try:
            with open(path, encoding="utf-8") as file:
                data = yaml.safe_load(file)
        except OSError as err:
            raise ScheduleError(f"Cannot read {path}: {err}") from err
        except yaml.YAMLError as err:
            raise ScheduleError(f"Invalid YAML in {path}: {err}") from err
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: Any) -> Schedule:
        if not isinstance(data, dict):
            raise ScheduleError("The schedule must be a YAML dictionary")
        lanes = tuple(str(c) for c in data.get("lanes") or ())
        if not lanes:
            raise ScheduleError("'lanes' is required (e.g. [C1, C2, ...])")
        zones = tuple(str(z) for z in data.get("zones") or ())
        closures = frozenset(_date(d, "closures") for d in data.get("closures") or ())
        try:
            last_entry = timedelta(minutes=int(data.get("last_entry_minutes") or 0))
        except (TypeError, ValueError) as err:
            raise ScheduleError("'last_entry_minutes' must be a number of minutes") from err

        days: dict[int, Day] = {}
        for name, content in (data.get("days") or {}).items():
            key = str(name).strip().lower()
            if key not in DAYS:
                raise ScheduleError(f"Unknown day: {name!r} (expected {', '.join(DAYS)})")
            days[DAYS.index(key)] = cls._day(key, content or {}, lanes, zones)
        return cls(lanes, zones, days, closures, last_entry, cls._source(data.get("source")))

    @staticmethod
    def _source(raw: Any) -> SourceInfo | None:
        if raw is None:
            return None
        if not isinstance(raw, dict):
            raise ScheduleError("'source' must be a dictionary (url, etag, last_modified)")

        def text(key: str) -> str | None:
            value = raw.get(key)
            return str(value).strip() or None if value is not None else None

        info = SourceInfo(text("url"), text("etag"), text("last_modified"))
        return info if (info.url or info.etag or info.last_modified) else None

    @staticmethod
    def _day(name: str, content: dict, lanes: tuple[str, ...], zones: tuple[str, ...]) -> Day:
        hours = content.get("opening")
        if not isinstance(hours, (list, tuple)) or len(hours) != 2:
            raise ScheduleError(f"{name}: 'opening' must be [start, end]")
        opening, closing = _time(hours[0], f"{name}.opening"), _time(hours[1], f"{name}.opening")
        if closing <= opening:
            raise ScheduleError(f"{name}: closing before opening")
        member_opening = None
        if content.get("member_opening") is not None:
            member_opening = _time(content["member_opening"], f"{name}.member_opening")
            if member_opening >= opening:
                raise ScheduleError(f"{name}: 'member_opening' must precede opening")

        reservations = []
        for i, r in enumerate(content.get("reservations") or (), 1):
            ctx = f"{name}, reservation #{i}"
            if not isinstance(r, dict):
                raise ScheduleError(f"{ctx}: must be a dictionary")
            start, end = _time(r.get("start"), ctx), _time(r.get("end"), ctx)
            if end <= start:
                raise ScheduleError(f"{ctx}: end ({end:%H:%M}) before start ({start:%H:%M})")
            r_zones = None
            if r.get("zones") is not None:
                if not zones:
                    raise ScheduleError(f"{ctx}: 'zones' used but no zone declared")
                r_zones = _names(r["zones"], zones, "zone", ctx)
                if r_zones == frozenset(zones):
                    r_zones = None
            reservations.append(
                Reservation(
                    name=str(r.get("name") or "Reserved"),
                    start=start,
                    end=end,
                    lanes=_names(r.get("lanes"), lanes, "lane", ctx),
                    zones=r_zones,
                    valid_from=_date(r["valid_from"], ctx) if r.get("valid_from") else None,
                    valid_until=_date(r["valid_until"], ctx) if r.get("valid_until") else None,
                )
            )
        return Day(opening, closing, tuple(reservations), member_opening)

    # ------------------------------------------------------------ computation
    def hours(
        self, day: date, tz: tzinfo | None = None, member: bool = False
    ) -> tuple[datetime, datetime, datetime] | None:
        """(opening, last entry, closing) of the day, or None if closed."""
        d = self.days.get(day.weekday())
        if d is None or day in self.closures:
            return None
        closing = datetime.combine(day, d.closing, tz)
        return datetime.combine(day, d.start(member), tz), closing - self.last_entry, closing

    def slots(self, day: date, tz: tzinfo | None = None, member: bool = False) -> list[Slot]:
        """Raw split of the day at every reservation start/end."""
        d = self.days.get(day.weekday())
        if d is None or day in self.closures:
            return []
        opening = d.start(member)
        active_reservations = [r for r in d.reservations if r.active(day)]
        bounds = {opening, d.closing}
        for r in active_reservations:
            bounds.update(t for t in (r.start, r.end) if opening < t < d.closing)
        sorted_bounds = sorted(bounds)

        result = []
        for a, b in zip(sorted_bounds, sorted_bounds[1:]):
            active = [r for r in active_reservations if r.start < b and r.end > a]
            taken: set[str] = set()
            partial: set[str] = set()
            for r in active:
                (taken if r.zones is None else partial).update(r.lanes)
            partial -= taken
            result.append(
                Slot(
                    start=datetime.combine(day, a, tz),
                    end=datetime.combine(day, b, tz),
                    free=tuple(c for c in self.lanes if c not in taken and c not in partial),
                    partial=tuple(c for c in self.lanes if c in partial),
                    activities=tuple(dict.fromkeys(r.name for r in active)),
                )
            )
        return result

    def windows(self, day: date, tz: tzinfo | None = None, member: bool = False) -> list[Slot]:
        """Identical consecutive slots merged (for display)."""
        merged: list[Slot] = []
        for c in self.slots(day, tz, member):
            p = merged[-1] if merged else None
            if p and (p.free, p.partial, p.activities) == (c.free, c.partial, c.activities):
                merged[-1] = Slot(p.start, c.end, p.free, p.partial, p.activities)
            else:
                merged.append(c)
        return merged

    def current(self, now: datetime, member: bool = False) -> Slot | None:
        """Current window, or None if the pool is closed."""
        for c in self.windows(now.date(), now.tzinfo, member):
            if c.start <= now < c.end:
                return c
        return None

    def next_window(
        self,
        now: datetime,
        min_lanes: int = 1,
        min_duration: timedelta = timedelta(minutes=30),
        horizon_days: int = 7,
        member: bool = False,
    ) -> Slot | None:
        """First window (ongoing or future) where at least `min_lanes` lanes
        stay free, the same lanes, for at least `min_duration` (remaining time
        if already started), and where one can still enter (before the last
        entry)."""
        for offset in range(horizon_days + 1):
            day = now.date() + timedelta(days=offset)
            hours = self.hours(day, now.tzinfo, member)
            if hours is None:
                continue
            last_entry = hours[1]
            items = [c for c in self.slots(day, now.tzinfo, member) if c.end > now]
            i = 0
            while i < len(items):
                common = set(items[i].free)
                if len(common) < min_lanes:
                    i += 1
                    continue
                j = i
                while (
                    j + 1 < len(items)
                    and items[j + 1].start == items[j].end
                    and len(common & set(items[j + 1].free)) >= min_lanes
                ):
                    j += 1
                    common &= set(items[j].free)
                start, end = items[i].start, items[j].end
                entry = max(start, now)
                if entry <= last_entry and end - entry >= min_duration:
                    return Slot(
                        start=start,
                        end=end,
                        free=tuple(c for c in self.lanes if c in common),
                        partial=(),
                        activities=tuple(
                            dict.fromkeys(o for c in items[i : j + 1] for o in c.activities)
                        ),
                    )
                i = j + 1
        return None


def _main(argv: list[str]) -> int:
    member = "--member" in argv
    argv = [a for a in argv if a != "--member"]
    if not 2 <= len(argv) <= 3:
        print(f"Usage: {argv[0]} schedule.yaml [YYYY-MM-DD] [--member]", file=sys.stderr)
        return 2
    try:
        schedule = Schedule.load(argv[1])
    except ScheduleError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    day = date.fromisoformat(argv[2]) if len(argv) == 3 else date.today()
    tz = datetime.now().astimezone().tzinfo
    hours = schedule.hours(day, tz, member)
    header = f"{DAYS[day.weekday()].capitalize()} {day}" + (" (member)" if member else "")
    if hours:
        header += f" — open {hours[0]:%H:%M}-{hours[2]:%H:%M}, last entry {hours[1]:%H:%M}"
    print(header)
    windows = schedule.windows(day, tz, member)
    if not windows:
        print("  closed (or day missing from the schedule)")
    for c in windows:
        partial = f" (+ partial: {','.join(c.partial)})" if c.partial else ""
        activities = " / ".join(c.activities) or "—"
        print(
            f"  {c.start:%H:%M}-{c.end:%H:%M}  {len(c.free)} free "
            f"{','.join(c.free) or '-':<18}{partial:<22} {activities}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
