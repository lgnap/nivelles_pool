# nivelles_pool — free lanes in Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)

Home Assistant integration showing how many lanes of the Nivelles swimming pool
(Piscine de la Dodaine, sportsnivelles.be) are entirely free, now and at the next good slot.

## Installation

### With HACS (recommended)

[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lgnap&repository=nivelles_pool&category=integration)

1. Click the button above, or in HACS add `https://github.com/lgnap/nivelles_pool`
   as a custom repository of type **Integration**.
2. Download **Nivelles pool** and restart Home Assistant.

### Manually

Copy `custom_components/nivelles_pool/` into `/config/custom_components/` and restart
Home Assistant.

### Configuration

[![Open your Home Assistant instance and start setting up Nivelles pool.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nivelles_pool)

1. Click the button above, or Settings -> Devices & services -> Add integration ->
   **Nivelles pool**.
2. Fill in the form:
   - **Name** (default `Pool`): device name, entity ids derive from it.
   - **Schedule file**: leave empty to use the bundled 2026-2027 schedule
     (`custom_components/nivelles_pool/schedule.yaml`), or give a path relative to
     `/config` or absolute.
   - **Member**: use the member opening hours (e.g. Thursday 7am).
   - **Minimum free lanes**, **minimum duration** (minutes) and **search horizon**
     (days) drive the "next slot" sensor.

Member mode can be toggled at any time with the **Member hours** switch (no reload).
Add the integration twice only if you want member and non-member values at the same time.
All fields except the name can be changed later with the entry's **Configure**
button; the entry reloads automatically.

A change to the schedule file is picked up at the next minute, without restart.
A broken YAML keeps the previous version and logs the error; a missing file makes
the entities unavailable until it comes back. If the file is invalid when the
integration starts, setup is retried automatically.

## Entities

| Entity | State | Useful attributes |
|---|---|---|
| `sensor.pool_free_lanes` | number of entirely free lanes (0 if closed) | `member`, `open`, `entry_allowed`, `opening`, `last_entry`, `closing`, `free_lanes`, `partial_lanes`, `activities`, `slot_end`, `today_schedule` |
| `sensor.pool_next_slot` | timestamp of the start of the next slot with >= `min_lanes` lanes for >= `min_duration_minutes` | `end`, `duration_minutes`, `ongoing`, `free_lanes`, `activities` |
| `switch.pool_member_hours` | member mode on/off (config entity); sensors recompute immediately | |


The next slot keeps the **same** free lanes over its whole duration.

Entity ids above assume a device named "Pool" with no area. Recent Home Assistant
versions prefix the entity id with the area chosen when adding the integration
(e.g. `sensor.outside_pool_free_lanes`); rename the entities or adapt the examples.

## Checking a transcription

```bash
python3 custom_components/nivelles_pool/schedule.py custom_components/nivelles_pool/schedule.yaml [YYYY-MM-DD] [--member]
```

In the YAML: `closures` (public holidays), `last_entry_minutes` (no access X min
before closing: no slot is offered after that) and, per day, `member_opening`
(early opening reserved for members, e.g. Thursday 7am).

## Examples

Markdown card of today's schedule:

```yaml
type: markdown
content: >
  {% for c in state_attr('sensor.pool_free_lanes', 'today_schedule') or [] %}
  **{{ c.start }}–{{ c.end }}**: {{ c.free }} free{% if c.activities %} — {{ c.activities | join(', ') }}{% endif %}
  {% endfor %}
```

Notification one hour before a good slot:

```yaml
automation:
  - alias: Pool - good slot in 1h
    triggers:
      - trigger: time
        at:
          entity_id: sensor.pool_next_slot
          offset: "-01:00:00"
    actions:
      - action: notify.notify
        data:
          message: >
            Pool at {{ as_timestamp(states('sensor.pool_next_slot')) | timestamp_custom('%H:%M') }}:
            {{ state_attr('sensor.pool_next_slot', 'lane_count') }} free lanes
            for {{ state_attr('sensor.pool_next_slot', 'duration_minutes') }} min.
```

## Regenerating the schedule from the official PDF

The season schedule is a vector PDF on sportsnivelles.be. To convert it:

```bash
pip install pymupdf
python3 tools/extract_pdf.py Planning_occupation_couloir_09_2026.pdf > custom_components/nivelles_pool/schedule.yaml
```

The script reads the coloured rectangles and the labels of the PDF (blue without text =
schools). Anomalies are reported on stderr. Then re-run the check command above.
The club's own labels (e.g. "Scolaires", "Aquagym") are kept as published, in French.

## Updating the schedule (maintainers)

The integration makes **no network calls**: it only reads the bundled (or configured)
YAML file. Schedule updates ship as releases. The club publishes a new PDF 4-6 times a
year, so:

1. `python3 tools/check_source.py` compares the `source:` block of
   `custom_components/nivelles_pool/schedule.yaml` with the PDF linked on the pool page
   (exit 0 = up to date, 1 = `NEW SCHEDULE: <url> ...`, 2 = error or link not found).
2. Download the PDF, then
   `python3 tools/extract_pdf.py PDF --url URL --head > new.yaml`
   (records the URL, ETag and Last-Modified in a `source:` block).
3. Review `closures`, `member_opening` and `last_entry_minutes` (not in the PDF) and
   run the checks described above.
4. Replace `custom_components/nivelles_pool/schedule.yaml`, bump the version in
   `manifest.json`, tag a release. Users update through HACS and restart Home Assistant.
