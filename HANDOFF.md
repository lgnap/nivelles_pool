# Handoff

## 2026-12-08 (later) — member switch (v0.4.0)

**Done**
- `switch.pool_member_hours` (config entity) toggles `entry.options["member"]` without reload;
  sensors read member live (`entity.py` base class shared with sensors). Translations, icons,
  manifest 0.4.0, README, CLAUDE.md updated. 65 tests green (5 runs), hassfest 0 invalid.
- Not committed.

**Next step**: commit, release v0.4.0; to-do items 4, 8 of CLAUDE.md.

## 2026-12-08 (end of day) — published on GitHub, release v0.3.0

**Done**
- Public repo https://github.com/lgnap/nivelles_pool (description, topics, MIT license),
  release `v0.3.0`. CI green: hassfest, HACS validation, tests.
- History rewritten before the first push: author/committer = GitHub noreply address
  (the private address was rejected by GH007), Claude trailer removed from the first commit.
- Owner's HA still runs a manual copy of v0.2.0 (same behaviour as v0.3.0).

**Next step**
- Owner: replace the manual install on their HA by the HACS install (remove
  `/config/custom_components/nivelles_pool`, add the custom repository in HACS, download,
  restart; the existing config entry is kept since the domain is the same).
- Optional: `categories` in the manifest (HACS warning), brand icon, submit to
  `hacs/default`; to-do items 3, 4, 8 of CLAUDE.md.

**Open questions**: poster vs PDF — waiting for the owner's photos of the 7 daily posters
(see "Open points" 1 in CLAUDE.md). The 45-minute rule is settled.
- 2026-12-08: the owner e-mailed info@sportsnivelles.be (piscine@ bounces: address not
  found) about the Wednesday mismatch
  (aquagym 12:30-13:30: C4-C6 in the PDF vs C5-C6 on the poster; morning school zones
  differ but give 0 free lanes either way) and asked which version is valid. Waiting
  for the reply; adjust the YAML accordingly. The PDF has no visible date (created
  2026-08-27 from `Planning_couloir2026-2027.xlsx`, uploaded 2026-08-28).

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

**Open questions**: see "Open points" in CLAUDE.md (poster vs PDF; the 45-minute rule is settled).

**Update (2026-12-08, later): new-PDF detection**
- Owner's decision: no network calls in the integration; updates ship as HACS releases.
- Done: `source.py` (link finder + `is_outdated`), `source:` block in the schedule YAML
  (`Schedule.source`), `tools/check_source.py`, `tools/extract_pdf.py --url/--etag/--last-modified/--head`,
  `tests/test_source.py` + fixture, README maintainers section, manifest 0.3.0. Not committed.
- Next: commit, HACS packaging (CLAUDE.md to-do 6), member hot-toggle (3).
