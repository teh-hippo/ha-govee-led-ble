"""Built-in scenes saved in Effect Studio by an earlier release run as the scene itself, at their saved speed."""

import base64
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.defaults import Defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content, scene_layer_content
from custom_components.ha_govee_led_ble.effects.scenes import catalogue_content, encode, layer_from_content
from custom_components.ha_govee_led_ble.models.catalogue import Scene as CatalogueScene
from custom_components.ha_govee_led_ble.models.catalogue import SceneOperation, SceneType
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Operations, Reports, Resolved, Specification
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu, SceneRoute
from custom_components.ha_govee_led_ble.protocol.frame import SharedValues, parse, serialize
from custom_components.ha_govee_led_ble.protocol.transport import Transfer, Upload, uploads
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import EffectBodies, layered_effect_body
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import scene_selector
from custom_components.ha_govee_led_ble.runtime.intents import Scene, frames
from tests.identified import resolve_for
from tests.lamps import HSCENEFORMAT, choices
from tests.lamps import NATIVE as CEILING_MODEL
from tests.lamps.editors import STUDIO
from tests.lamps.layered import BLANK_LAYER

LISTED_CEILING_MODEL = resolve_for(CEILING_MODEL, firmware="1.00.41", hardware="1.04.03", protocol="1/3")
CURRENT_SCENE_FORMAT_MODEL = resolve_for(HSCENEFORMAT, firmware="1.06.10", hardware="1.00.05")
CURRENT_RGBIC_MODEL = resolve_for(STUDIO, firmware="1.06.10", hardware="1.00.05", protocol="10/1")


def test_opaque_catalogue_scene_compiles_and_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    body = bytes.fromhex("01000000000000000100000000")
    scene = CatalogueScene("Test", 23, SceneType.GRAFFITI, body, scene_format=7, template=(1, 2))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _catalogue: {"test": scene})
    content = catalogue_content(CURRENT_RGBIC_MODEL, scene)
    assert content == _saved(1, 2)
    assert encode(CURRENT_RGBIC_MODEL, content, scene) == body
    compiled = compile_content(CURRENT_RGBIC_MODEL, content)
    sent = frames(CURRENT_RGBIC_MODEL, compiled.intent)
    assert sent == frames(CURRENT_RGBIC_MODEL, Scene("test"))
    [(end, envelope)] = uploads(sent)
    assert end == len(sent) - 2 and envelope[2:14] == b"\x07" + body[2:]
    assert sent[-1] == scene_selector(scene.code)


def _saved(scene_id: int, effect_id: int, speed: int | None = None) -> dict[str, object]:
    """A scene_builtin item as the earlier release stored it."""
    return {
        "kind": "scene_builtin",
        "template": {"scene_id": scene_id, "effect_id": effect_id},
        "speed_index": speed,
    }


def _upload(param: bytes) -> Upload:
    return Upload(0x58, b"\x5a" + param[1:], Transfer.BYTE_INDEX)


async def test_native_scene_speed_sets_every_layer_and_starts_at_its_default(hass, monkeypatch) -> None:
    # Sunset Glow's catalogue body: the first layer runs at 50, not the slider default of 70.
    body = base64.b64decode(
        "QQEBAWQAA68AA6EABxj7VgcAAQIDBAUGBwgJCgsMDQ4PEBESExQVFhcP/38AGBkaYmNkZWZsbW50dXZ3EP+3ABscHR4f"
        "ICEiIyQlJicoMDEn/588KSorLC0yMzQ1Njc4OTo7PD0+P0BBQkNERUZHSElKS0xNTk9QUVJTAv+VBS4vE/+GAFRVVldYWVpb"
        "XF1eX2BhZ2hpamsR/wAAb3BxcnN4eXp7fH1+f4CBgoMyZAQAAv//AAAAADsAAy0AAhj7VgdISUpLTE1OT1BRUlNUVVZXWFla"
        "W1xdXl8M/wAAYGFiY2RlZmdoaWprRmQBAAH//wAAAABHAAM5AAIY//8ADA0ODxAREhMUFRYXGBkaGxwdHh8gISIjGP9/ACQl"
        "JicoKSorLC0uLzAxMjM0NTY3ODk6O0ZkAgAB//8AAAAA"
    )
    ids = (11276, 18596)
    scene = CatalogueScene(
        "Sunset Glow",
        8480,
        SceneType.NATIVE,
        body,
        native_family=693,
        template=ids,
        speed_default=70,
        speed_range=(1, 100),
    )
    assert LISTED_CEILING_MODEL.scenes is not None
    model = replace(
        LISTED_CEILING_MODEL,
        product=replace(CEILING_MODEL, sku="HMATRIXSCENE"),
        declarations=(
            Specification.light(
                power=Operations.power,
                brightness=Operations.percent(confirm=Reports.ack),
                confirm_power=Reports.power,
                confirm_rgb=Reports.ack,
                confirm_white=Reports.ack,
            ),
            Specification.scenes(
                SceneMenu(LISTED_CEILING_MODEL.scenes.catalogue),
                SceneRoute(
                    scene_formats=frozenset(),
                    uploads=True,
                    selects_every_scene=False,
                    confirm_start=False,
                    operations=frozenset({SceneOperation.NATIVE}),
                    native_upload=_upload,
                    native_speeds=choices.scene_speeds(),
                    upload_reply="status",
                ),
                confirm=Reports.mode,
                speed_names=(),
                start=Operations.scene_selector,
                edited_start=None,
            ),
        ),
    )
    key = "sunset glow"
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.scenes.scenes", lambda _: {key: scene})
    content = catalogue_content(model, scene)
    assert content == {**_saved(*ids), "speed_index": 70}
    defaults = Defaults(hass)
    await defaults.load()
    for speed in (None, 40, 1, 100, 70):
        edited = {**content, "speed_index": speed}
        sent = frames(model, compile_content(model, edited).intent)
        [(_, envelope)] = uploads(sent)
        expected = bytearray(body)
        expected[0] = 0x5A
        for offset in (173, 234, 307):
            expected[offset] = 70 if speed is None else speed
        assert envelope[3 : 3 + len(body)] == expected
        assert sent[-1][:6] == bytes.fromhex("33 05 04 20 21 00")
        assert await defaults.set_scene("lamp", model, *ids, edited, "now") == (speed not in (None, 70))
        assert frames(model, defaults.saved_scene("lamp", key, scene) or Scene(key)) == sent
    for rejected in (0, 101, True, 40.5):
        with pytest.raises(EffectError, match="speed index"):
            compile_content(model, {**content, "speed_index": rejected})


def test_preset_and_scene_layers_share_one_content_shape() -> None:
    expected = preset_layer_content(BLANK_LAYER)
    body = (
        parse(
            EffectBodies.LayeredEffect,
            layered_effect_body((layer_from_content(expected),)),
        )
        .records[0]
        .body
    )

    assert scene_layer_content(body) == expected


def test_unknown_catalogue_selection_preserves_parameters_and_layer_alignment() -> None:
    expected = preset_layer_content(BLANK_LAYER)
    encoded = layered_effect_body((layer_from_content(expected),))
    record = parse(EffectBodies.LayeredEffect, encoded).records[0]
    raw = serialize(record.body, record.len_body)
    unknown = raw[:1] + bytes.fromhex("fe 12 34") + raw[4:]
    body = parse(SharedValues.EffectLayer, unknown)
    expected["selection"] = {"type": 254, "param_1": 18, "param_2": 52}
    assert scene_layer_content(body) == expected
    assert serialize(body, len(unknown)) == unknown
    with pytest.raises(EffectError, match="unknown layer selection"):
        layer_from_content(expected)


def test_saved_scene_requires_catalogue_identity_even_with_a_body() -> None:
    with pytest.raises(EffectError, match="catalogue entry"):
        compile_content(CURRENT_RGBIC_MODEL, {"kind": "scene_layered", "layers": [preset_layer_content(BLANK_LAYER)]})


@pytest.mark.parametrize(
    ("model", "item", "scene"),
    [
        (LISTED_CEILING_MODEL, _saved(18444, 28608), "sunrise"),
        (CURRENT_SCENE_FORMAT_MODEL, _saved(29884, 41599), "dracarys"),
    ],
)
def test_a_saved_builtin_scene_sends_what_choosing_the_scene_sends(model: Resolved, item, scene: str) -> None:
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
def test_an_editable_scene_refuses_a_boolean_speed(model: Resolved, scene_type: SceneType) -> None:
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
    with pytest.raises(EffectError, match="non-empty"):
        encode(CURRENT_RGBIC_MODEL, {**content, "layers": []}, scene)
    for change, reason in (({"area": []}, "area"), ({"palette": "red"}, "sequence"), ({"excess": "zz"}, "invalid")):
        with pytest.raises(EffectError, match=reason):
            encode(CURRENT_RGBIC_MODEL, {**content, "layers": [{**layers[0], **change}]}, scene)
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
        (CURRENT_SCENE_FORMAT_MODEL, _saved(1013, 11836)),
    ],
)
def test_a_scene_from_another_catalogue_is_refused(model: Resolved, saved: dict[str, object]) -> None:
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
                "unknown_stride_tail": None,
            }
        ],
        "palette": [[255, 0, 0]],
        "padding_len": 0,
    }

    decoded = catalogue_content(CURRENT_RGBIC_MODEL, scene, encode(CURRENT_RGBIC_MODEL, content, scene))

    assert decoded["unknown_flag"] is False
    assert decoded["steps"][0]["unknown_stride_tail"] is None
    assert catalogue_content(CURRENT_RGBIC_MODEL, scene, b"\x03")["kind"] == "scene_builtin"
    layout_one = bytes.fromhex("9301ff0000000100ff00")
    assert catalogue_content(CURRENT_RGBIC_MODEL, scene, layout_one)["kind"] == "scene_builtin"
    with pytest.raises(EffectError, match="layout-1 palette scene uploads are not supported"):
        encode(CURRENT_RGBIC_MODEL, {**content, "layout": 1}, scene)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("kind", "scene_layered", "does not match"),
        ("colour_stride", 4, "stride"),
        ("brightness_flag", 1, "brightness_flag"),
        ("unknown_flag", 0, "unknown_flag"),
        ("steps", [{}] * 256, "scene steps"),
        ("steps", [None], "scene step must"),
        ("palette", "red", "scene palette"),
    ],
)
def test_saved_palette_refuses_incompatible_edits(field, value, reason) -> None:
    assert CURRENT_RGBIC_MODEL.scenes is not None
    scene = next(s for s in CURRENT_RGBIC_MODEL.scenes.by_name.values() if s.scene_type is SceneType.PALETTE)
    draft = {"kind": "scene_palette", "layout": 0, "colour_stride": 3, "brightness_flag": False, "steps": []}
    with pytest.raises(EffectError, match=reason):
        encode(CURRENT_RGBIC_MODEL, {**draft, field: value}, scene)
