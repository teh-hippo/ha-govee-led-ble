"""Every model offers its golden effect names and aliases, for each identity recorded.

fixtures/<model>_effects.json holds the names for each identity it lists under "identities" (plain and prefixed
names, and option combinations); each golden key starts with the identity it holds names for.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effect_names import entries, native_categories, normalise, resolve
from custom_components.ha_govee_led_ble.models import vocab
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Model

FIXTURES = Path(__file__).parent / "fixtures"
OPTIONS = {
    "default": {},
    "families_music_only": {"effect_families": ["music"]},
    "categories_scenes": {"effect_categories": ["scenes"]},
    "categories_empty": {"effect_categories": []},
}


def _fixture(sku: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{MODELS[sku].folder}_effects.json").read_text(encoding="utf-8"))


def golden(sku: str) -> dict[str, Any]:
    return {key: names for key, names in _fixture(sku).items() if key != "identities"}


def identity(sku: str, label: str) -> Model:
    found = _fixture(sku)["identities"][label]
    protocol_id = tuple(found["protocol_id"]) if found["protocol_id"] else None
    wifi_firmware, wifi_hardware = found["wifi"] or (None, None)
    return vocab.resolve(
        MODELS[sku],
        found["firmware"],
        found["hardware"],
        protocol_id,
        wifi_firmware=wifi_firmware,
        wifi_hardware=wifi_hardware,
    )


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


@pytest.mark.parametrize("sku", sorted(MODELS))
def test_every_model_has_golden_effect_names(sku: str) -> None:
    path = FIXTURES / f"{MODELS[sku].folder}_effects.json"
    assert path.is_file(), f"capture {path.name} with tools/rebuild_baseline/effect_names.py"
    assert {key.split("/")[0] for key in golden(sku)} == _fixture(sku)["identities"].keys()


@pytest.mark.parametrize(
    ("sku", "key"),
    [
        (sku, key)
        for sku in sorted(MODELS)
        if (FIXTURES / f"{MODELS[sku].folder}_effects.json").is_file()
        for key in sorted(golden(sku))
    ],
)
def test_effect_names_and_aliases_match_the_golden_names(sku: str, key: str) -> None:
    label, options, style = key.split("/")
    native = native_categories(MODELS[sku], OPTIONS[options])
    matches_golden(entries(identity(sku, label), native, prefix=style == "prefix"), golden(sku)[key])
