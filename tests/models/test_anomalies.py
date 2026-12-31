"""Every anomaly is named by a lamp, and every one a lamp names is recorded."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
MODELS = ROOT / "custom_components/ha_govee_led_ble/models"


def test_lamps_and_the_record_name_the_same_anomalies() -> None:
    entries = (ROOT / "docs/anomalies.md").read_text().partition("\n## Entries\n")[2]
    recorded = {title.lower().replace(" ", "-") for title in re.findall(r"^### (.+)$", entries, re.MULTILINE)}
    named = {
        name
        for source in MODELS.rglob("*.py")
        for name in re.findall(r"docs/anomalies\.md#([\w-]+)", source.read_text())
    }
    assert recorded
    assert named == recorded
