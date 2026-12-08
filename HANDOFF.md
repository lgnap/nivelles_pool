# Handoff

## 2026-12-08 (end of day) — HACS packaging

**Done**
- Commits on `main` (owner identity, nothing pushed): English + rename, config flow (v0.2.0,
  installed and checked on the owner's HA), source tracking + `tools/check_source.py`
  (v0.3.0), README HACS badge + My HA buttons.
- `hacs.json`, `.github/workflows/validate.yml` (hassfest, HACS validation, tests).
  hassfest passes locally (podman); HACS validation can only run on GitHub.

**Next step (owner)**
- Create the public repo `github.com/lgnap/nivelles_pool` (description + topics
  `home-assistant`, `hacs`, `integration`), push `main`, check the Actions, publish release
  `v0.3.0`. Claude never pushes to GitHub.
- Then: replace the manual install on the owner's HA by the HACS install.

**Open questions**: see "Open points" in CLAUDE.md (45-minute rule, poster vs PDF).

## 2026-12-08 — config flow + coordinator (v0.2.0)

**Done**
- UI config flow + options flow (reload), `NivellesPoolCoordinator`, `CoordinatorEntity`
  sensors with `device_info`, `icons.json`, `strings.json` + en/fr translations.
- YAML sensor platform removed. Schedule moved to
  `custom_components/nivelles_pool/schedule.yaml` (bundled default, empty `schedule` option).
- Tests: 26 green (14 schedule, 8 sensor, 4 config flow), stable over 5 runs.
- README and CLAUDE.md updated.

**Next step**
- ~~Install on the real HA Supervised and check the UI flow~~ done: installed on HA 2026.12.0,
  entry created through the UI, both sensors match the CLI for 2026-12-08 (member, min 3 lanes).
- Next: commit, then PDF change detection with alert (owner's choice), then HACS level 1.
- CLAUDE.md to-do: member hot-toggle (3), HACS packaging (6).

**Open questions**: see "Open points" in CLAUDE.md.

## 2026-12-08 — HA tests of the sensor platform

**Done**
- `.venv` venv (Python 3.14, HA 2026.10.4, pytest-homeassistant-custom-component 0.13.375).
- `tests/test_sensor.py`: 7 HA tests, `tests/conftest.py`, `pytest.ini` (asyncio auto,
  pythonpath). 21/21 green, stable over 15 runs. No deprecation warnings:
  the imports of `sensor.py` are fine for current HA. No change to `sensor.py`.
- Pitfalls noted in `CLAUDE.md` (section "HA test pitfalls").
- Whole repo translated to English and the integration renamed `piscine_couloirs` ->
  `nivelles_pool` (domain, folder, `planning.py` -> `schedule.py`, YAML keys and
  entity ids; see CLAUDE.md for the new names). Club data labels stay in French.

**Next step**
- Install on the real HA Supervised (copy `custom_components/nivelles_pool` +
  `nivelles_pool_schedule.yaml` into `/config`, declare the platform in YAML).
- Then priority 2 of CLAUDE.md: config flow + `DataUpdateCoordinator`.

**Open questions**: see "Open points" in CLAUDE.md (45-minute rule, poster vs PDF).

**Update (2026-12-08, later): new-PDF detection**
- Owner's decision: no network calls in the integration; updates ship as HACS releases.
- Done: `source.py` (link finder + `is_outdated`), `source:` block in the schedule YAML
  (`Schedule.source`), `tools/check_source.py`, `tools/extract_pdf.py --url/--etag/--last-modified/--head`,
  `tests/test_source.py` + fixture, README maintainers section, manifest 0.3.0. Not committed.
- Next: commit, HACS packaging (CLAUDE.md to-do 6), member hot-toggle (3).
