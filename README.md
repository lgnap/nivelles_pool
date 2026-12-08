# nivelles_pool — free lanes in Home Assistant

## Installation

1. Copy `custom_components/nivelles_pool/` into `/config/custom_components/`.
2. Copy `nivelles_pool_schedule.yaml` into `/config/` and complete the other days.
3. In `configuration.yaml`:

```yaml
sensor:
  - platform: nivelles_pool
    name: Pool
    schedule: nivelles_pool_schedule.yaml   # relative to /config (or absolute path)
    min_lanes: 4                            # for the "next slot" sensor
    min_duration: "00:45:00"
    horizon_days: 7
    member: false                           # true = include member-only slots
```

To follow both cases, declare the platform twice with different names
(e.g. `name: Pool` and `name: Pool member` with `member: true`).

4. Restart HA once. After that, any change to the YAML is picked up at the next
   minute. A broken YAML keeps the previous version and logs the error.

## Entities

| Entity | State | Useful attributes |
|---|---|---|
| `sensor.pool_free_lanes` | number of entirely free lanes (0 if closed) | `member`, `open`, `entry_allowed`, `opening`, `last_entry`, `closing`, `free_lanes`, `partial_lanes`, `activities`, `slot_end`, `today_schedule` |
| `sensor.pool_next_slot` | timestamp of the start of the next slot with ≥ `min_lanes` lanes for ≥ `min_duration` | `end`, `duration_minutes`, `ongoing`, `free_lanes`, `activities` |

The next slot keeps the **same** free lanes over its whole duration.

## Checking a transcription

```bash
python3 custom_components/nivelles_pool/schedule.py nivelles_pool_schedule.yaml [YYYY-MM-DD] [--member]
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
python3 tools/extract_pdf.py Planning_occupation_couloir_09_2026.pdf > nivelles_pool_schedule.yaml
```

The script reads the coloured rectangles and the labels of the PDF (blue without text =
schools). Anomalies are reported on stderr. Then re-run the check command above.
The club's own labels (e.g. "Scolaires", "Aquagym") are kept as published, in French.
