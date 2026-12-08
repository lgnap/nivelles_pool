#!/usr/bin/env python3
"""Maintainer tool: has sportsnivelles.be published a new lane-schedule PDF?

Usage: check_source.py [schedule.yaml]
Exit codes: 0 up to date, 1 new schedule published, 2 network/parse error or no link.
"""
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "nivelles_pool"
sys.path.insert(0, str(PKG))

from schedule import Schedule, ScheduleError  # noqa: E402
from source import find_schedule_link, is_outdated  # noqa: E402

PAGE = "https://www.sportsnivelles.be/piscine-de-la-dodaine"
HEADERS = {"User-Agent": "nivelles_pool-maintainer-check"}


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else str(PKG / "schedule.yaml")
    try:
        schedule = Schedule.load(path)
        req = urllib.request.Request(PAGE, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            html = resp.read().decode(resp.headers.get_content_charset() or "utf-8", "replace")
        link = find_schedule_link(html, PAGE)
        if link is None:
            print(f"ERROR: no schedule PDF link found on {PAGE}", file=sys.stderr)
            return 2
        req = urllib.request.Request(link.url, method="HEAD", headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            etag, modified = resp.headers.get("ETag"), resp.headers.get("Last-Modified")
    except (OSError, ScheduleError, urllib.error.URLError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    outdated = is_outdated(schedule.source, link.url, etag, modified)
    if outdated is None:
        print(f"{path} has no `source` block: cannot compare. Published: {link.url}")
        return 1
    if outdated:
        print(f"NEW SCHEDULE: {link.url} (etag {etag}, last-modified {modified})")
        return 1
    print("up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
