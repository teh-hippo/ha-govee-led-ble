"""The drawn scenes that run in a chosen direction."""

import pytest

from custom_components.ha_govee_led_ble.defaults import Defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H6020"])
assert MODEL.scenes is not None
SCENES = MODEL.scenes.by_name
DIRECTION = 6  # in the assembled upload: count, subtype, marker, length, kind and speed come first


def _direction(sent: list[bytes]) -> int:
    [(_, envelope)] = uploads(sent)
    return envelope[DIRECTION + 1]


@pytest.mark.parametrize(
    ("key", "default", "other"),
    [("romantic", 4, 5), ("soothing", 8, 9), ("stacking", 5, 4), ("smudge", 2, 1)],
)
async def test_a_scene_runs_and_is_kept_in_the_chosen_direction(hass, key: str, default: int, other: int) -> None:
    scene = SCENES[key]
    assert scene.template is not None
    scene_id, effect_id = scene.template
    plain = frames(MODEL, Scene(key))
    content = catalogue_content(MODEL, scene)
    assert content["direction"] == default == _direction(plain)
    assert frames(MODEL, compile_content(MODEL, content).intent) == plain

    chosen = {**content, "direction": other}
    sent = frames(MODEL, compile_content(MODEL, chosen).intent)
    assert _direction(sent) == other
    assert sent[-1] == plain[-1]

    defaults = Defaults(hass)
    await defaults.load()
    assert await defaults.set_scene("lamp", MODEL, scene_id, effect_id, chosen, "now")
    saved = defaults.saved_scene("lamp", key, scene)
    assert saved is not None
    assert frames(MODEL, saved) == sent
    assert catalogue_content(MODEL, scene, saved.body, saved.speed)["direction"] == other
    assert not await defaults.set_scene("lamp", MODEL, scene_id, effect_id, content, "now")


def test_only_the_directions_a_scene_offers_are_accepted() -> None:
    romantic = catalogue_content(MODEL, SCENES["romantic"])
    for direction in (1, True, "up"):
        with pytest.raises(EffectError, match="direction"):
            compile_content(MODEL, {**romantic, "direction": direction})
    other = catalogue_content(MODEL, SCENES["candy crush"])
    assert "direction" not in other
    with pytest.raises(EffectError, match="direction"):
        compile_content(MODEL, {**other, "direction": 4})


def test_speed_and_direction_combine() -> None:
    content = {**catalogue_content(MODEL, SCENES["romantic"]), "speed_index": 33, "direction": 5}
    [(_, envelope)] = uploads(frames(MODEL, compile_content(MODEL, content).intent))
    assert envelope[DIRECTION : DIRECTION + 2] == bytes((33, 5))
