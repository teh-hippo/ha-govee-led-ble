"""Editable matrix drawings use different coordinate and image payloads."""

import zlib
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.frame import parse_exact, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import (
    fragment_byte_indexed,
    fragment_word_indexed,
    uploads,
    word_indexed_uploads,
)
from custom_components.ha_govee_led_ble.runtime.intents import AuthoredUpload, frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for

CURTAIN = resolve_for(MODELS["H70B1"], protocol="1/1")
RASTER = resolve_for(MODELS["H6020"], protocol="1/1")
COORDINATES = resolve_for(MODELS["H6022"], protocol="1/1")
DRAWINGS = {"curtain": CURTAIN, "raster": RASTER, "coordinates": COORDINATES}


def _payload(model, content) -> bytes:
    intent = compile_content(model, content, diy_code=37).intent
    assert isinstance(intent, AuthoredUpload)
    return intent.payload


@pytest.mark.parametrize(("model", "transport"), [(COORDINATES, 0xA3), (RASTER, 0xA4), (CURTAIN, 0xA3)])
def test_canvas_uses_declared_geometry_and_confirmed_slot(model, transport) -> None:
    content = catalogue(model)["drawing"]["content"]
    with pytest.raises(EffectError):
        compile_content(model, content)
    sent = frames(model, compile_content(model, content, diy_code=37).intent)
    assert sent[0][0] == transport
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")
    with pytest.raises(EffectError):
        compile_content(RASTER if model is COORDINATES else COORDINATES, content, diy_code=37)


def test_new_curtain_picture_starts_still() -> None:
    intent = compile_content(CURTAIN, catalogue(CURTAIN)["drawing"]["content"], diy_code=37).intent
    assert isinstance(intent, AuthoredUpload)
    drawing = parse_exact(schema_root("h70b1").CurtainDrawing, intent.payload)
    assert drawing.layers[0].record.controls.speed == 0


def test_curtain_animation_uses_single_panel_picture_upload() -> None:
    content = catalogue(CURTAIN)["drawing"]["content"]
    layer = {**content["layers"][0], "role": "frame"}
    content.update(mode="animation", layers=[layer, {**layer, "action": 8, "speed": 100, "duration": 30000}])
    intent = compile_content(CURTAIN, content, diy_code=37).intent
    assert isinstance(intent, AuthoredUpload)
    ((_, envelope),) = uploads(frames(CURTAIN, intent))
    assert envelope[2:9] == bytes.fromhex("53 ffffff 64 01 02")
    drawing = parse_exact(schema_root("h70b1").CurtainDrawing, intent.payload)
    first, second = drawing.layers
    assert first.len_record == len(first.record.image) + 9
    assert first.record.image[16:26] == bytes.fromhex("00000014 0000001a 0802")
    assert zlib.decompress(first.record.image[41:-16]) == b"\x00\xff" + bytes(26 * 61 - 2)
    assert first.record.controls.priority == 1
    assert intent.payload.endswith(bytes.fromhex("08 64 64 02 3075"))
    assert second.record.controls.duration == 30000


def _text_layer(**changes: Any) -> dict[str, Any]:
    text = {"value": "Hi!", "colour": [1, 2, 3], "size": "large", "position": "bottom"} | changes
    return {
        "role": "overlay",
        "target": "all",
        "action": 4,
        "speed": 9,
        "duration": 3000,
        "priority": 1,
        "pixels": [],
        "text": text,
    }


@pytest.mark.parametrize(
    ("words", "record"),
    [
        ("Hi!", "1300 02 02 03 486921 010203 ffffff 01 04 09 64 02 b80b"),
        ("", "1000 02 02 00 010203 ffffff 01 04 09 64 02 b80b"),
    ],
)
def test_curtain_text_layer_shares_the_picture_with_painted_layers(words, record) -> None:
    content = catalogue(CURTAIN)["drawing"]["content"]
    content["layers"] = [content["layers"][0], _text_layer(value=words)]
    payload = _payload(CURTAIN, content)
    assert payload.endswith(bytes.fromhex(record))
    drawing = parse_exact(schema_root("h70b1").CurtainDrawing, payload)
    assert [layer.record.controls.priority for layer in drawing.layers] == [1, 2]
    assert drawing.layers[1].record.value == words.encode()


@pytest.mark.parametrize(
    "layer",
    [
        _text_layer(value="x" * 51),
        _text_layer(value="50%"),
        _text_layer(value="né"),
        _text_layer(size="huge"),
        _text_layer(position="left"),
        _text_layer() | {"action": 0},
        _text_layer() | {"action": 255},
        _text_layer() | {"pixels": [None] * 520},
    ],
)
def test_curtain_text_outside_the_limits_is_refused(layer) -> None:
    content = catalogue(CURTAIN)["drawing"]["content"]
    content["layers"] = [layer]
    with pytest.raises(EffectError):
        _payload(CURTAIN, content)


def test_curtain_text_fills_the_length_limit_and_holds_no_motion() -> None:
    content = catalogue(CURTAIN)["drawing"]["content"]
    content["layers"] = [_text_layer(value="x" * 50) | {"speed": 0}]
    payload = _payload(CURTAIN, content)
    assert payload[6:8] == bytes.fromhex("4200")
    assert payload.endswith(bytes.fromhex("01 04 00 64 01 b80b"))


@pytest.mark.parametrize("model", [RASTER, COORDINATES])
def test_text_is_refused_where_the_lamp_draws_none(model) -> None:
    content = catalogue(model)["drawing"]["content"]
    content["layers"] = [_text_layer() | {"target": content["layers"][0]["target"]}]
    with pytest.raises(EffectError):
        _payload(model, content)


def test_only_the_curtain_offers_text_and_pictures() -> None:
    offered = {name: catalogue(model)["drawing"] for name, model in DRAWINGS.items()}
    assert {name: (bool(rules["text"]), rules["pictures"]) for name, rules in offered.items()} == {
        "curtain": (True, True),
        "raster": (False, False),
        "coordinates": (False, False),
    }


def test_curtain_limits_are_checked_before_upload() -> None:
    content = catalogue(CURTAIN)["drawing"]["content"]
    layer = content["layers"][0]
    content["layers"] *= 5
    _payload(CURTAIN, content)
    with pytest.raises(EffectError, match="layer count"):
        _payload(CURTAIN, {**content, "layers": [*content["layers"], layer]})
    with pytest.raises(EffectError, match="overlay or animation"):
        _payload(CURTAIN, {**content, "mode": "mixed"})
    layer["pixels"] = [[i % 256, i * 7 % 256, i * 31 % 256] for i in range(520)]
    with pytest.raises(EffectError, match="97"):
        _payload(CURTAIN, content)


def test_coordinate_colours_are_grouped_by_first_cell() -> None:
    content = catalogue(COORDINATES)["drawing"]["content"]
    pixels = content["layers"][0]["pixels"]
    pixels[12], pixels[131] = [0, 255, 0], [255, 0, 0]
    payload = _payload(COORDINATES, content)
    assert payload == bytes.fromhex(
        "5a ffffff 64 00 01 1a00 03 0c00 02 02 ff0000 00 83 01 00ff00 0c 32 64 00 00 01 1027 00000000"
    )
    parse_exact(schema_root(COORDINATES.schema).MatrixScene, payload)


def test_rotation_is_a_single_overlay_action() -> None:
    content = catalogue(COORDINATES)["drawing"]["content"]
    content["layers"][0]["action"] = 9
    payload = _payload(COORDINATES, content)
    assert parse_exact(schema_root(COORDINATES.schema).MatrixScene, payload).layers.layers[0].body.action == 9
    content["layers"] *= 2
    with pytest.raises(EffectError, match="only on a drawing of one overlay"):
        _payload(COORDINATES, content)


def test_coordinate_default_upload() -> None:
    payload = _payload(COORDINATES, catalogue(COORDINATES)["drawing"]["content"])
    assert fragment_byte_indexed(0x58, payload) == [
        bytes.fromhex("a3000102585affffff6400011400030600010129"),
        bytes.fromhex("a3ffff00000032640000011027000000000000c3"),
    ]


def test_coordinate_upload_limit_excludes_activation() -> None:
    content = catalogue(COORDINATES)["drawing"]["content"]
    pixels = content["layers"][0]["pixels"]
    pixels[:77] = [[index % 76, 0, 1] for index in range(77)]
    intent = compile_content(COORDINATES, content, diy_code=37).intent
    assert len(frames(COORDINATES, intent)) == 24 + 1
    pixels[77] = pixels[0]
    with pytest.raises(EffectError, match="24"):
        compile_content(COORDINATES, content, diy_code=37)


def test_coordinate_priority_depends_on_playback() -> None:
    content = catalogue(COORDINATES)["drawing"]["content"]
    layer = content["layers"][0]
    content["layers"] = [layer, {**layer, "duration": 30000, "speed": 1}]
    schema = schema_root(COORDINATES.schema).MatrixScene
    overlay = parse_exact(schema, _payload(COORDINATES, content)).layers
    assert [item.body.priority for item in overlay.layers] == [1, 2]
    content["mode"] = "mixed"
    layer["priority"] = 3
    content["layers"][1]["role"] = "frame"
    mixed = parse_exact(schema, _payload(COORDINATES, content)).layers
    assert mixed.show_type == 255
    assert [(item.body.show_type, item.body.priority, item.body.duration) for item in mixed.layers] == [
        (0, 3, 10000),
        (1, 1, 30000),
    ]


def test_raster_mixed_banks_use_full_canvas_and_local_ordinals() -> None:
    content = catalogue(RASTER)["drawing"]["content"]
    layer = content["layers"][0]
    content["mode"] = "mixed"
    content["layers"] = [
        {**layer, "role": "frame", "duration": 25000, "action": 8},
        {**layer, "role": "foreground", "target": "base", "pixels": [None] * 230 + [[0, 255, 0]], "action": 4},
        {**layer, "role": "background", "target": "lamp"},
        {**layer, "role": "frame", "speed": 1, "duration": 100},
    ]
    payload = _payload(RASTER, content)
    ((_, envelope),) = word_indexed_uploads(fragment_word_indexed(0x58, payload))
    upload = parse_exact(schema_root(RASTER.schema).WordIndexedUploadBody, envelope)
    assert upload.drawing.len_effect == len(payload) - 2
    root = upload.drawing.effect.body
    assert root.group_mode == 255
    assert root.top.layers[0].record.kind == 2
    assert [item.record.ordinal for item in root.middle.layers] == [1, 2]
    assert root.middle.layers[0].record.duration == 25000
    assert root.middle.layers[1].record.speed == 1
    assert bytes.fromhex("08326401a8610000") in payload
    base = root.bottom.layers[0].record
    assert (base.kind, base.ordinal) == (3, 1)
    assert base.image[:33] == bytes.fromhex("89504e470d0a1a0a 0000000d 49484452 00000015 0000000b 0802000000 1fa9512a")
    assert base.image[37:41] == b"IDAT"
    assert zlib.decompress(base.image[41:-16]) == bytes(11 * (1 + 21 * 3) - 3) + b"\x00\xff\x00"
    assert zlib.crc32(base.image[37:-16]) == int.from_bytes(base.image[-16:-12])


@pytest.mark.parametrize(
    ("format", "change"),
    [
        ("coordinates", {"speed": 0}),
        ("coordinates", {"target": "lamp"}),
        ("coordinates", {"action": 11}),
        ("coordinates", {"priority": 2}),
        ("coordinates", {"pixels": [[1, 2, True]] * 132}),
        ("coordinates", {"pixels": [None] * 132}),
        ("curtain", {"action": 9}),
        ("raster", {"pixels": [[255, 0, 0]] * 210}),
        ("raster", {"speed": 0}),
        ("raster", {"role": "frame"}),
        ("raster", {"duration": 101}),
        ("raster", {"duration": 25010}),
        ("raster", {"action": False}),
        ("raster", {"image": "opaque"}),
    ],
)
def test_invalid_layer_is_not_encoded(format, change) -> None:
    model = DRAWINGS[format]
    content = catalogue(model)["drawing"]["content"]
    content["layers"][0].update(change)
    with pytest.raises(EffectError):
        _payload(model, content)


def test_a_layer_moved_to_another_part_keeps_its_action_and_paint() -> None:
    content = catalogue(RASTER)["drawing"]["content"]
    content["layers"][0].update(target="base", action=2)  # an action the lamp part offers and the base does not
    payload = _payload(RASTER, content)
    ((_, envelope),) = word_indexed_uploads(fragment_word_indexed(0x58, payload))
    root = parse_exact(schema_root(RASTER.schema).WordIndexedUploadBody, envelope).drawing.effect.body
    [record] = [layer.record for layer in root.middle.layers]
    assert (record.kind, record.action) == (3, 2)


@pytest.mark.parametrize(
    ("format", "role", "count"),
    [("raster", "background", 5), ("raster", "frame", 10), ("raster", "foreground", 5), ("coordinates", "frame", 3)],
)
def test_mixed_bank_limits(format, role, count) -> None:
    model = DRAWINGS[format]
    content = catalogue(model)["drawing"]["content"]
    content["mode"] = "mixed"
    content["layers"][0]["role"] = role
    content["layers"] *= count
    _payload(model, content)
    content["layers"].append(content["layers"][0])
    with pytest.raises(EffectError):
        _payload(model, content)
