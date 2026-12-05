"""Every model offers its golden effect names and aliases, for each identity recorded.

fixtures/<model>_effects.json holds the names for each identity below (plain and prefixed names, and option
combinations).
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effect_names import entries, native_categories, normalise, resolve
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Model, ProtocolId, apply_rules
from tests.models.test_baseline import WIFI

FIXTURES = Path(__file__).parent / "fixtures"
OPTIONS = {
    "default": {},
    "families_music_only": {"effect_families": ["music"]},
    "categories_scenes": {"effect_categories": ["scenes"]},
    "categories_empty": {"effect_categories": []},
}
# Each golden key names the identity (firmware, hardware, protocol ID) it holds names for.
IDENTITIES: dict[str, dict[str, tuple[str, str, ProtocolId | None]]] = {
    "H617A": {"modern": ("1.06.10", "1.00.05", None), "pending": ("1.05.00", "1.00.05", None)},
    "H618A": {
        "modern": ("1.06.00", "1.00.02", (2, 1)),
        "legacy": ("1.05.00", "1.00.01", None),
        "pact3-hw3": ("1.05.00", "3.00.00", (3, 1)),
    },
    "H6199": {
        "pact2-frk-fw1.10.4": ("1.10.04", "3.02.01", (2, 1)),
        "pact2-fw1.5": ("1.05.00", "3.00.00", (2, 1)),
        "pact1-telink-fw1.6.0": ("1.06.00", "1.00.05", (1, 1)),
        "pact1-telink-fw1.6.1": ("1.06.01", "1.00.05", (1, 1)),
    },
}


def golden(sku: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{MODELS[sku].folder}_effects.json").read_text(encoding="utf-8"))


def identity(sku: str, label: str) -> Model:
    wifi_firmware, wifi_hardware = WIFI.get((sku, label), (None, None))
    return apply_rules(MODELS[sku], *IDENTITIES[sku][label], wifi_firmware=wifi_firmware, wifi_hardware=wifi_hardware)


def matches_golden(projected: tuple[Any, ...], expected: dict[str, Any]) -> None:
    listed = ["off", *(entry.display_label for entry in projected)] if expected["effect_list"] else []
    assert listed == expected["effect_list"]
    assert {entry.display_label: sorted(entry.aliases) for entry in projected} == expected["aliases"]
    labels = {normalise(label) for label in expected["aliases"]}
    shared = Counter(alias for aliases in expected["aliases"].values() for alias in aliases)
    for label, (source, value) in expected["values"].items():
        for alias in expected["aliases"][label]:
            if shared[alias] > 1 and alias not in labels:
                with pytest.raises(ValueError, match="ambiguous"):
                    resolve(projected, alias)
                continue
            chosen = resolve(projected, alias)
            assert chosen is not None and (chosen.source, chosen.value) == (source, value), alias


def test_every_model_has_golden_effect_names() -> None:
    assert set(IDENTITIES) == set(MODELS)


@pytest.mark.parametrize(("sku", "key"), [(sku, key) for sku in sorted(IDENTITIES) for key in sorted(golden(sku))])
def test_effect_names_and_aliases_match_the_golden_names(sku: str, key: str) -> None:
    label, options, style = key.split("/")
    native = native_categories(MODELS[sku], OPTIONS[options])
    matches_golden(entries(identity(sku, label), native, prefix=style == "prefix"), golden(sku)[key])
