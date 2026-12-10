"""Built-in scenes saved in Effect Studio by an earlier release run as the scene itself, at their saved speed."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content, encode
from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.vocab import Model, resolve
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from tests.lamps import HEARLY as EARLY_MODEL
from tests.lamps import HRGBIC as RGBIC_MODEL
from tests.lamps import NATIVE as CEILING_MODEL

LISTED_CEILING_MODEL = resolve(CEILING_MODEL, "1.00.41", "1.04.03", (1, 3))
CURRENT_EARLY_MODEL = resolve(EARLY_MODEL, "1.06.10", "1.00.05")
CURRENT_RGBIC_MODEL = resolve(RGBIC_MODEL, "1.06.10", "1.00.05", (10, 1))


def _saved(scene_id: int, effect_id: int, speed: int | None = None) -> dict[str, object]:
    """A scene_builtin item as the earlier release stored it."""
    return {
        "kind": "scene_builtin",
        "template": {"scene_id": scene_id, "effect_id": effect_id},
        "speed_index": speed,
    }


@pytest.mark.parametrize(
    ("model", "item", "scene"),
    [
        (LISTED_CEILING_MODEL, _saved(18444, 28608), "sunrise"),
        (CURRENT_EARLY_MODEL, _saved(29884, 41599), "dracarys"),
    ],
)
def test_a_saved_builtin_scene_sends_what_choosing_the_scene_sends(model: Model, item, scene: str) -> None:
    compiled = compile_content(model, item)
    assert frames(model, compiled.intent) == frames(model, Scene(scene))
    assert compiled.signature.startswith("scene:")


def test_a_saved_speed_changes_only_the_scene_layers_that_hold_it() -> None:
    default = frames(LISTED_CEILING_MODEL, compile_content(LISTED_CEILING_MODEL, _saved(18445, 28609)).intent)
    slower = frames(LISTED_CEILING_MODEL, compile_content(LISTED_CEILING_MODEL, _saved(18445, 28609, 0)).intent)
    assert slower != default and slower[-1] == default[-1]  # same scene started, other layer speeds
    with pytest.raises(ValueError, match="no speed option"):
        frames(LISTED_CEILING_MODEL, Scene("graffiti", 99))


@pytest.mark.parametrize(
    ("model", "scene_type"),
    [
        (CURRENT_RGBIC_MODEL, SceneType.PALETTE),
        (CURRENT_RGBIC_MODEL, SceneType.LAYERED),
        (LISTED_CEILING_MODEL, SceneType.NATIVE),
    ],
)
def test_an_editable_scene_refuses_a_boolean_speed(model: Model, scene_type: SceneType) -> None:
    assert model.scenes is not None
    scene = next(
        scene
        for scene in model.scenes.by_name.values()
        if scene.scene_type == scene_type and model.scenes.accepts(scene)
    )
    content = {**catalogue_content(model, scene), "speed_index": True}

    with pytest.raises(EffectError, match="speed index"):
        compile_content(model, content)


def test_an_edited_layered_scene_keeps_its_own_speeds_without_a_speed_choice() -> None:
    assert CURRENT_RGBIC_MODEL.scenes is not None
    key, scene = next(
        (key, scene)
        for key, scene in CURRENT_RGBIC_MODEL.scenes.by_name.items()
        if scene.scene_type is SceneType.LAYERED
        and scene.speed_options > 1
        and CURRENT_RGBIC_MODEL.scenes.accepts(scene)
    )
    content = catalogue_content(CURRENT_RGBIC_MODEL, scene)
    layers = content["layers"]
    page = next(page for page in scene.speed_pages if page.move_in or page.move_all or page.colour_speed)
    layer = layers[page.page]
    if page.move_in:
        layer["selected_movement"]["speed"] = (page.move_in[-1] + 1) % 256
    elif page.move_all:
        layer["overall_movement"]["speed"] = (page.move_all[-1] + 1) % 256
    else:
        layer["colour_speed"] = (page.colour_speed[-1] + 1) % 256
    body = encode(CURRENT_RGBIC_MODEL, {**content, "speed_index": None}, scene)

    authored = frames(CURRENT_RGBIC_MODEL, Scene(key, body=body))
    catalogue_speed = frames(CURRENT_RGBIC_MODEL, Scene(key, scene.speed_default, body))

    assert authored != catalogue_speed


@pytest.mark.parametrize(
    ("model", "saved"),
    [
        (LISTED_CEILING_MODEL, _saved(29884, 41599)),
        (CURRENT_EARLY_MODEL, _saved(1013, 11836)),
    ],
)
def test_a_scene_from_another_catalogue_is_refused(model: Model, saved: dict[str, object]) -> None:
    with pytest.raises(EffectError):
        compile_content(model, saved)


def test_palette_scene_layout_zero_round_trips_but_layout_one_is_not_uploadable() -> None:
    assert CURRENT_RGBIC_MODEL.scenes is not None
    scene = next(
        scene
        for scene in CURRENT_RGBIC_MODEL.scenes.by_name.values()
        if scene.scene_type is SceneType.PALETTE and CURRENT_RGBIC_MODEL.scenes.accepts(scene)
    )
    content = {
        "kind": "scene_palette",
        "layout": 0,
        "colour_stride": 3,
        "brightness_flag": False,
        "unknown_flag": False,
        "steps": [
            {
                "colour": [255, 0, 0],
                "value": 1,
                "inline_colour": None,
                "unknown_extra": None,
            }
        ],
        "palette": [[255, 0, 0]],
        "padding_len": 0,
    }

    decoded = catalogue_content(CURRENT_RGBIC_MODEL, scene, encode(CURRENT_RGBIC_MODEL, content, scene))

    assert decoded["unknown_flag"] is False
    assert decoded["steps"][0]["unknown_extra"] is None
    layout_one = bytes.fromhex("9301ff0000000100ff00")
    assert catalogue_content(CURRENT_RGBIC_MODEL, scene, layout_one)["kind"] == "scene_builtin"
    with pytest.raises(EffectError, match="layout-1 palette scene uploads are not supported"):
        encode(CURRENT_RGBIC_MODEL, {**content, "layout": 1}, scene)
