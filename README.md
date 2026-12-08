# nivelles_pool — free lanes in Home Assistant

## Installation

1. Copy `custom_components/nivelles_pool/` into `/config/custom_components/` and restart HA.
2. Settings -> Devices & services -> Add integration -> **Nivelles pool**.
3. Fill in the form:
   - **Name** (default `Pool`): device name, entity ids derive from it.
   - **Schedule file**: leave empty to use the bundled 2026-2027 schedule
     (`custom_components/nivelles_pool/schedule.yaml`), or give a path relative to
     `/config` or absolute.
   - **Member**: use the member opening hours (e.g. Thursday 7am).
   - **Minimum free lanes**, **minimum duration** (minutes) and **search horizon**
     (days) drive the "next slot" sensor.

You can add the integration several times (e.g. one entry for members, one not).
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
