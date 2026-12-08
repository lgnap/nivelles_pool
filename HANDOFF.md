# Handoff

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
