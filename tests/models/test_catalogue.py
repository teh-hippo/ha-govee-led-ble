"""A lamp's own scene catalogue, accepting another model's scene names for compatibility."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.effect_names import entries, resolve
from custom_components.ha_govee_led_ble.models import vocab
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames

STANDARD_UPLOADS = vocab.resolve(H6199, "1.06.01", "1.00.05", (2, 1))
assert STANDARD_UPLOADS.scenes is not None
MODEL = replace(STANDARD_UPLOADS, scenes=replace(STANDARD_UPLOADS.scenes, compatible="h617a"))
OWN, OTHER = scenes("h6199"), scenes("h617a")


def test_the_other_catalogues_names_reach_the_same_scene() -> None:
    assert MODEL.scenes is not None
    named = MODEL.scenes.by_name
    former, own = next(iter(named.aliases.items()))
    assert former not in OWN

    assert frames(MODEL, Scene(former)) == frames(MODEL, Scene(own))
    listed = entries(MODEL, frozenset({"scenes"}), prefix=False)
    assert [entry.value for entry in listed if entry.value == former] == []  # listed once, under its own name
    found = resolve(listed, OTHER[former].label)
    assert found is not None and found.value == own


def test_a_scene_only_the_other_catalogue_has_runs_as_it_has_it() -> None:
    assert MODEL.scenes is not None
    named = MODEL.scenes.by_name
    added = [key for key in OTHER if key not in OWN and key not in named.aliases]

    assert added
    assert all(named.scenes[key] == OTHER[key] for key in added)
    assert {key: named.scenes[key] for key in OWN} == OWN


def test_every_spelling_the_other_catalogues_name_was_known_by_still_resolves() -> None:
    assert MODEL.scenes is not None
    former, own = next(iter(MODEL.scenes.by_name.aliases.items()))
    label = OTHER[former].label
    listed = entries(MODEL, frozenset({"scenes"}), prefix=False)

    for spelling in (f"Scene: {label}", f"{label} [Scene]", f"Scene: {label} [Built-in]", f"{label} [Scene, Built-in]"):
        found = resolve(listed, spelling)
        assert found is not None and found.value == own, spelling
