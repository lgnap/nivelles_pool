"""Make the repository's `custom_components/` visible to Home Assistant during tests.

The pytest-homeassistant-custom-component plugin puts its own `custom_components`
package (testing_config) first on the path: we append ours to it.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

try:
    import custom_components
except ImportError:  # HA missing: only the schedule.py tests run
    pass
else:
    path = str(ROOT / "custom_components")
    if path not in custom_components.__path__:
        custom_components.__path__.append(path)
