# nivelles_pool — context for Claude Code

Custom Home Assistant integration that tells how many lanes of the Nivelles swimming
pool (sportsnivelles.be) are entirely free, right now and at the next good slot. The
owner is a senior developer (PHP/Symfony, comfortable with Python) and runs Home
Assistant Supervised. Code, comments, docs and commit messages in English (the code is published). Chat replies to the owner in French.

## Current state (v0.1.0, working prototype)

- `custom_components/nivelles_pool/schedule.py`: model + YAML parser + computation.
  **No HA dependency** (only PyYAML), tested, usable from the CLI:
  `python3 custom_components/nivelles_pool/schedule.py nivelles_pool_schedule.yaml 2026-12-09 [--member]`
- `custom_components/nivelles_pool/sensor.py`: **legacy YAML** `sensor` platform
  (`async_setup_platform`), 2 entities: free lanes right now, next slot
  (timestamp). 1 min polling, reloads the YAML when its mtime changes.
  Tested in a real HA (2026.10.4) via `tests/test_sensor.py`; never deployed on
  the owner's HA Supervised.
- `nivelles_pool_schedule.yaml`: complete 2026-2027 season schedule (7 days), generated
  from the PDF then completed by hand (closures, members, last entry).
- `tools/extract_pdf.py`: converts the official PDF (vector, Excel export) to YAML
  by reading the coloured rectangles and the labels with PyMuPDF. Result checked
  visually on Wednesday morning and Thursday evening.
- `tests/test_schedule.py`: 14 pytest tests on `schedule.py` (all green).
- `tests/test_sensor.py`: 7 HA tests (states/attributes, member, closed, missing file,
  invalid YAML then fixed, previous version kept, file deleted).
  Skipped without `pytest-homeassistant-custom-component`.
- `docs/sources/`: official PDF, photo of the poster (Wednesday), screenshot of the website hours.

## Data model (know this before touching the code)

- 6 lanes C1–C6 (rows of the PDF grid) × 10 zones Z1–Z10 (columns, along the
  pool). A lane is **free** if it has no reservation, **partial** if only some
  zones are taken (unusable for swimming lengths).
- Morning school groups occupy zones across the whole width -> 0 free lanes.
  "Public" cells are not reservations (ignored).
- Outside reservations, while open = free. Gaps between PDF slots
  (e.g. Tuesday 08:25-08:30) are therefore considered free.
- `next_window()` looks for a window where **the same lanes** stay free
  (intersection), with at least `min_duration` remaining, and where one can still
  enter (`closing - last_entry_minutes`). The returned start remains the real start
  of the window even if it is ongoing (avoids a state that changes every minute).
- `member: true` (sensor config) uses the day's `member_opening` (Thursday 7am).
- PyYAML reads an unquoted `14:30` as a sexagesimal integer (870): handled in `_time`.
- YAML schema keys are English (`lanes`, `closures`, `last_entry_minutes`, `days`,
  `monday`..`sunday`, `opening`, `member_opening`, `reservations`, `name`, `start`,
  `end`, `valid_from`, `valid_until`); the club's reservation names ("Scolaires",
  "Aquagym", ...) stay in French as published.

## Open points / decisions to confirm with the user

1. **45-minute rule**: interpreted as "no more entry after closing − 45 min".
   If it means "out of the water at that time", the windows must also be shortened.
2. **The photographed poster (Wednesday) differs from the PDF**: slots and zones of
   the morning school groups, aquagym C5-C6 on the poster vs C4-C6 in the PDF. The YAML
   follows the PDF. Which one is authoritative?
3. Sunday has no reservation in the PDF -> 6 free lanes 8am-6pm.
4. Public holidays taken as-is from the website (no Easter Monday listed).

## To do (by priority)

1. ~~Test in HA~~ (done, 2026-12-08). Remaining: install it on the real HA.
2. **Config flow (UI)** instead of legacy YAML: schedule file, name,
   min_lanes, min_duration, horizon, member; options flow to change them. Keep
   the YAML import if simple. Move to a shared `DataUpdateCoordinator`
   (today each entity re-reads via `ScheduleSource`).
3. **Hot-toggle member**: an integration `switch` or `select` entity rather than a
   frozen option (today: declare the platform twice).
4. Update at slot change time rather than 1 min polling
   (`async_track_point_in_time`) — optional.
5. `translations/fr.json` + `en.json`, `strings.json`, icons, `device_info` to
   group the entities.
6. HACS packaging: `hacs.json`, GitHub workflow `hassfest` + `HACS validation`,
   `codeowners`/`documentation` of the manifest (current GitHub URL = placeholder).
7. Option: `nivelles_pool.reload` service and/or automatic download of the season
   PDF + extraction (the file name changes every season, to confirm).
8. Tests for `tools/extract_pdf.py` on the PDF in `docs/sources/` (YAML snapshot).

## Conventions

- Python ≥ 3.12 (current HA), type hints, no new runtime dependency without reason
  (PyYAML is already provided by HA; PyMuPDF only for `tools/`).
- No blocking I/O in the event loop (executor or coordinator).
- `schedule.py` must stay independent of HA and covered by the existing tests.
- Run `.venv/bin/python -m pytest -q tests` before considering a task done
  (venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements_dev.txt`).
  With the system `python3`, the HA tests are skipped.

## HA test pitfalls

- The pytest-ha plugin ships its own `custom_components` package (testing_config)
  that shadows ours: `tests/conftest.py` appends our folder to its `__path__`.
  Do not create `custom_components/__init__.py` (useless, breaks the HACS structure).
- HA polling runs as a background task: `async_block_till_done(wait_background_tasks=True)`,
  otherwise the state is read before `update()` finishes (flaky tests).
- freezegun freezes `time.time()`: `async_fire_time_changed(..., fire_all=True)` so that
  the polling timer fires.
