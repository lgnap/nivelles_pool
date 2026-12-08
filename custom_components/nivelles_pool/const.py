"""Constants of the Nivelles pool integration."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

DOMAIN = "nivelles_pool"

CONF_SCHEDULE = "schedule"
CONF_MEMBER = "member"
CONF_MIN_LANES = "min_lanes"
CONF_MIN_DURATION = "min_duration_minutes"
CONF_HORIZON = "horizon_days"

DEFAULT_NAME = "Pool"
DEFAULT_SCHEDULE = ""  # empty = bundled schedule
DEFAULT_MEMBER = False
DEFAULT_MIN_LANES = 1
DEFAULT_MIN_DURATION = 30
DEFAULT_HORIZON = 7

BUNDLED_SCHEDULE = Path(__file__).parent / "schedule.yaml"

UPDATE_INTERVAL = timedelta(minutes=1)
