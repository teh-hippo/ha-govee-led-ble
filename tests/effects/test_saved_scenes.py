"""Built-in scenes saved in Effect Studio by an earlier release run as the scene itself, at their saved speed."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.h60a6 import MODEL as H60A6
from custom_components.ha_govee_led_ble.models.h617e import MODEL as H617E
from custom_components.ha_govee_led_ble.models.vocab import Model, resolve
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames

LISTED_H60A6 = resolve(H60A6, "1.00.41", "1.04.03", (1, 3))
CURRENT_H617E = resolve(H617E, "1.06.10", "1.00.05")


def _saved(sku: str, scene_id: int, effect_id: int, speed: int | None = None) -> dict[str, object]:
    """A scene_builtin item as the earlier release stored it."""
    return {
        "kind": "scene_builtin",
        "template": {"sku": sku, "scene_id": scene_id, "effect_id": effect_id},
        "speed_index": speed,
    }


@pytest.mark.parametrize(
    ("model", "item", "scene"),
    [
        (LISTED_H60A6, _saved("H60A6", 18444, 28608), "sunrise"),
        (CURRENT_H617E, _saved("H617E", 29884, 41599), "dracarys"),
        (CURRENT_H617E, _saved("H617A", 1013, 11836), "forest"),  # saved for another model: the scene with its body
    ],
)
def test_a_saved_builtin_scene_sends_what_choosing_the_scene_sends(model: Model, item, scene: str) -> None:
    compiled = compile_content(model, item)
    assert frames(model, compiled.intent) == frames(model, Scene(scene))
    assert compiled.signature.startswith("scene:")


def test_the_saved_speed_is_kept() -> None:
    default = frames(LISTED_H60A6, compile_content(LISTED_H60A6, _saved("H60A6", 18445, 28609)).intent)
    slower = frames(LISTED_H60A6, compile_content(LISTED_H60A6, _saved("H60A6", 18445, 28609, 0)).intent)
    assert default == frames(LISTED_H60A6, Scene("graffiti"))
    assert slower != default and slower[-1] == default[-1]  # same scene started, other layer speeds


def test_a_scene_from_another_catalogue_is_refused() -> None:
    with pytest.raises(EffectError):
        compile_content(LISTED_H60A6, _saved("H617E", 29884, 41599))


def test_a_speed_option_the_scene_lacks_is_refused() -> None:
    with pytest.raises(ValueError, match="no speed option"):
        frames(LISTED_H60A6, Scene("graffiti", 99))
