# nivelles_pool — context for Claude Code

Custom Home Assistant integration that tells how many lanes of the Nivelles swimming
pool (sportsnivelles.be) are entirely free, right now and at the next good slot. The
owner is a senior developer (PHP/Symfony, comfortable with Python) and runs Home
Assistant Supervised. Code, comments, docs and commit messages in English (the code is published). Chat replies to the owner in French.

## Current state (v0.4.0, member switch)

- `custom_components/nivelles_pool/schedule.py`: model + YAML parser + computation.
  **No HA dependency** (only PyYAML), tested, usable from the CLI:
  `python3 custom_components/nivelles_pool/schedule.py schedule.yaml 2026-12-09 [--member]`
- `custom_components/nivelles_pool/` UI integration (config flow, no YAML support):
  `config_flow.py` (user step + `OptionsFlowWithReload`; name in `data`, the rest in
  `options`), `coordinator.py` (`NivellesPoolCoordinator`, `ScheduleSource`, 1 min
  polling, reloads the YAML when its mtime changes, `ScheduleError` -> `UpdateFailed`),
  `sensor.py` (2 `CoordinatorEntity`: free lanes, next slot; `device_info`),
  `const.py`, `icons.json`, `strings.json` + `translations/{en,fr}.json`
  (`en.json` is identical to `strings.json`).
- Member switch (`switch.py`, `entity.py`): `MemberSwitch` (config category) writes
  `entry.options["member"]` with `async_update_entry` (no reload: only the options flow
  triggers `async_schedule_reload`, and only when `OptionsFlowWithReload` is used) then calls
  `coordinator.async_update_listeners()`. Entities read the member mode live through
  `NivellesPoolEntity.member`; never cache it at construction. The switch follows the
  coordinator availability like the sensors. Tests: `tests/test_switch.py` (4).
  Tested with pytest-homeassistant-custom-component (HA 2026.10.4) and installed on the
  owner's HA Supervised (2026.12.0, 2026-12-08): states match the CLI.
- `custom_components/nivelles_pool/schedule.yaml`: bundled complete 2026-2027 season
  schedule (7 days), generated from the PDF then completed by hand (closures, members,
  last entry). Config value `schedule` empty = this file; else a path relative to
  `/config` or absolute.
- `tools/extract_pdf.py`: converts the official PDF (vector, Excel export) to YAML
  by reading the coloured rectangles and the labels with PyMuPDF. Result checked
  visually on Wednesday morning and Thursday evening.
- `tests/test_schedule.py`: 14 pytest tests on `schedule.py` (all green).
- `tests/test_sensor.py`: 8 HA tests on config entries (states/attributes, member, closed,
  missing file, invalid YAML then fixed, previous version kept, file deleted, bundled
  schedule). `tests/test_config_flow.py`: 4 tests (user flow, errors, multiple entries,
  options flow + reload).
  Skipped without `pytest-homeassistant-custom-component`.
- `custom_components/nivelles_pool/source.py` (stdlib only, no HA): `find_schedule_link(html, base_url)`
  finds the schedule PDF on the pool page; `is_outdated(source, url, etag, last_modified)`.
  The schedule YAML has an optional `source: {url, etag, last_modified}` block
  (`Schedule.source`, `SourceInfo`). `tools/check_source.py` (maintainer CLI) compares it with
  the website; `tools/extract_pdf.py --url URL [--head|--etag|--last-modified]` emits the block.
  Tests: `tests/test_source.py` (fixture `tests/fixtures/pool_page.html`, saved 2026-12-08).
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
- **45-minute rule (confirmed by the owner, 2026-12-08)**: no more entry after
  `closing - last_entry_minutes`, but swimmers already in the water may stay until
  closing. So windows run until closing; only entry is cut (`entry_allowed`, and
  `next_window()` does not propose a window one can no longer enter).
- `member: true` (entry option) uses the day's `member_opening` (Thursday 7am).
- PyYAML reads an unquoted `14:30` as a sexagesimal integer (870): handled in `_time`.
- YAML schema keys are English (`lanes`, `closures`, `last_entry_minutes`, `days`,
  `monday`..`sunday`, `opening`, `member_opening`, `reservations`, `name`, `start`,
  `end`, `valid_from`, `valid_until`); the club's reservation names ("Scolaires",
  "Aquagym", ...) stay in French as published.

## Open points / decisions to confirm with the user

1. **The photographed poster (Wednesday) differs from the PDF**: slots and zones of
   the morning school groups, aquagym C5-C6 on the poster vs C4-C6 in the PDF. The YAML
   follows the PDF. The posters are the pool's official notice boards ("valves") and may
   be more up to date than the website. Proposed rule: when they differ, the posters win;
   the PDF stays the default source (it can be fetched and extracted). Plan: the owner
   photographs the posters of all 7 days (plus their date and the opening hours at the
   entrance) into `docs/sources/`; then compare every day with the YAML and fix it.
2. Sunday has no reservation in the PDF -> 6 free lanes 8am-6pm.
3. Public holidays taken as-is from the website (no Easter Monday listed).

## To do (by priority)

1. ~~Test in HA, install on the owner's HA~~ (done, 2026-12-08).
2. ~~Config flow (UI) + options flow + `DataUpdateCoordinator`~~ (done, 2026-12-08).
3. ~~Hot-toggle member~~ (done, v0.4.0: `switch.py`, see "Member switch").
4. Update at slot change time rather than 1 min polling
   (`async_track_point_in_time`) — optional.
5. ~~translations, `strings.json`, icons, `device_info`~~ (done). Remaining: brand
   assets if wanted.
6. ~~HACS packaging~~ (done, 2026-12-08): `hacs.json`, `.github/workflows/validate.yml`
   (hassfest, HACS validation with `ignore: brands`, tests), README badges/My HA buttons.
   hassfest passes locally:
   `podman run --rm -v "$PWD/custom_components/nivelles_pool:/github/workspace/custom_components/nivelles_pool:ro,Z" ghcr.io/home-assistant/hassfest`.
   Remaining (owner): create the public GitHub repo `lgnap/nivelles_pool` (description,
   topics), push, publish a release `v0.3.0`; optionally brand icon, then submit to
   `hacs/default`.
7. ~~Detect a new PDF~~: done as the maintainer tool `tools/check_source.py` (no network in HA,
   owner's decision). Remaining option: `nivelles_pool.reload` service.
8. Tests for `tools/extract_pdf.py` on the PDF in `docs/sources/` (YAML snapshot).

## Data source

- Pool page: https://www.sportsnivelles.be/piscine-de-la-dodaine (Joomla HTML). It links the
  schedule as `<a href="/images/2026/Planning_occupation_couloir_09_2026.pdf">Horaire des
  couloirs à partir de septembre 2026</a>. The link text is the most reliable signal.
- Other PDFs on that page must not match: `politique_confidentialite_siteInternet.pdf`,
  `ROI-GENERAL-RCA-2019.pdf`. Past schedule file names had no convention
  (`Planning_occupation_2024.pdf`, `Planning_Autonmne1.pdf`, `PlanningCouloirsEte2022.pdf`,
  `planningCouloirs06032023.pdf`, ...); some say "Planning" without "couloir".
- Contacts: `piscine@sportsnivelles.be` (linked on the pool page) bounces (2026-12-08);
  use `info@sportsnivelles.be` (general contact), phone 067 21 55 87. The site hides
  most addresses with Joomla e-mail cloaking (JavaScript), so a plain grep misses them.
- Current PDF (2026-12-08): ETag `"6a91314e-47474"`, Last-Modified `Fri, 28 Aug 2026 06:57:18 GMT`,
  291956 bytes. The PDF changes 4-6 times a year.

## Conventions

- Git: published on GitHub (`origin` = https://github.com/lgnap/nivelles_pool). Commits use the
  owner's identity with the GitHub noreply address set in the repo's local `user.email`
  (a private address is rejected by GH007). No Claude author, signature or trailer; Claude
  never pushes: the owner pushes over https (an ssh push would use the claude-bot key).
- Release: bump `version` in `manifest.json`, commit, push, `gh release create vX.Y.Z --generate-notes`
  (owner). HACS offers the update to users.

- The integration makes no network calls; schedule updates ship as releases (owner's decision).

- Python ≥ 3.12 (current HA), type hints, no new runtime dependency without reason
  (PyYAML is already provided by HA; PyMuPDF only for `tools/`).
- No blocking I/O in the event loop (executor or coordinator).
- `schedule.py` must stay independent of HA and covered by the existing tests.
- Run `.venv/bin/python -m pytest -q tests` before considering a task done
  (venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements_dev.txt`).
  With the system `python3`, the HA tests are skipped.

## HA test pitfalls

- Test modules share helpers by `from test_sensor import ...` (no `tests` package).
- In schedule YAML, `member_opening` is a single time (opening only), not a range.

- The pytest-ha plugin ships its own `custom_components` package (testing_config)
  that shadows ours: `tests/conftest.py` appends our folder to its `__path__`.
  Do not create `custom_components/__init__.py` (useless, breaks the HACS structure).
- HA polling runs as a background task: `async_block_till_done(wait_background_tasks=True)`,
  otherwise the state is read before `update()` finishes (flaky tests).
- freezegun freezes `time.time()`: `async_fire_time_changed(..., fire_all=True)` so that
  the polling timer fires.
- With a coordinator, a missing/invalid schedule at setup puts the entry in
  `SETUP_RETRY` (no unavailable entities): tests reload the entry or tick time past the
  retry timer (`freezer.tick(2 min)` + `async_fire_time_changed(fire_all=True)`).
  A file that breaks *after* setup makes the entities unavailable (`UpdateFailed`).
- `OptionsFlowWithReload` reloads only when the options really changed and forbids
  update listeners on the entry.
- The `min_duration` option is stored in minutes (`min_duration_minutes`), not a timedelta.

## Owner's Home Assistant (for manual testing)

- SSH via the "Terminal & SSH" add-on: `ssh -i ~/.ssh/claude-bot -p 2222 root@10.0.5.55`
  (host port 22 is closed). `/config` is HA's config dir; `ha core check`,
  `ha core restart`, `ha core logs -n 5000`; `jq` is available, `python3` is not.
- Deploy: `tar --exclude=__pycache__ -czf - -C custom_components nivelles_pool | ssh … 'tar -xzf - -C /config/custom_components'`,
  then `ha core restart` (ask the owner first: it interrupts their automations).
- No API token access (forbidden by the owner's rules): ask the owner to paste states
  from Developer tools → States.
- New HA versions prefix entity ids with the area: on the owner's HA they are
  `sensor.outside_pool_free_lanes` / `sensor.outside_pool_next_slot`.
