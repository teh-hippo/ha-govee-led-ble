"""Native saved content uses its declared family, with named bodies and acknowledged starts."""

import base64
import json
from copy import deepcopy
from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest

from custom_components.ha_govee_led_ble.defaults import catalogue_template
from custom_components.ha_govee_led_ble.effect_names import supported_categories
from custom_components.ha_govee_led_ble.effects import compiler, native
from custom_components.ha_govee_led_ble.models import catalogue
from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h60a6 import bodies
from custom_components.ha_govee_led_ble.models.product import Operations, Reports
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.scenes import (
    EVERY_SCENE_OPERATION,
    SceneMenu,
    SceneOffer,
    SceneRoutes,
    bind_scenes,
)
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import Transfer, uploads, word_indexed_uploads
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype, composed_scene
from custom_components.ha_govee_led_ble.runtime.intents import NativeEffect, Scene, frames
from custom_components.ha_govee_led_ble.studio import projection
from tests import lamps
from tests.identified import resolve_for
from tests.templates import templates

ACCUMULATION = resolve_for(lamps.ACCUMULATION)
HRGBIC = resolve_for(lamps.HRGBIC)
NATIVE = resolve_for(lamps.NATIVE, protocol="1/3")


def _layers(data: bytes) -> Any:
    return parse(bodies.Wire.NativeLayersBody, data, root=bodies.Wire())


RED = [255, 0, 0]
DIY: dict[str, Any] = {
    "kind": "native_diy",
    "family": 797,
    "layers": [{"type": "diy", "kind": 8, "speed": 50, "palette": [RED], "mode": 1}],
    "backgrounds": [RED],
    "background_brightness": 15,
}
PAINT: dict[str, Any] = {
    "kind": "native_paint",
    "family": 798,
    "layers": [
        {
            "type": "paint",
            "groups": [{"colour": RED, "indices": [0, 3]}],
            "action": 1,
            "speed": 50,
            "brightness": 100,
            "priority": 1,
            "duration": 1000,
            "opaque": "00000000",
        }
    ],
    "background": [0, 0, 0],
    "background_brightness": 100,
    "show_type": 1,
}


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {NATIVE.sku: NATIVE.product}):
        yield


@pytest.mark.parametrize("variant", [0, 1])
@pytest.mark.parametrize("lights", [1, 9, 21])
def test_accumulation_template_round_trips_and_uses_its_upload_route(variant, lights) -> None:
    model = replace(
        ACCUMULATION,
        declarations=tuple(
            replace(item, count=lights) if item is ACCUMULATION.layout else item for item in ACCUMULATION.declarations
        ),
    )
    template = catalogue_template(model, f"template:native:{variant}")
    assert projection.catalogue(model)["accumulations"][variant]["id"] == f"template:native:{variant}"
    assert templates(model)[f"template:native:{variant}"] == template
    compiled = compiler.compile_content(model, template)
    assert isinstance(compiled.intent, NativeEffect)
    body = compiled.intent.body
    assert native.content(body, 948) == template
    sent = frames(model, compiled.intent)
    assert sent[-1].hex() == "33050afe000000000000000000000000000000c2"
    if variant == 0:
        assert [frame.hex() for frame in sent] == [
            "a3000102582232010007ff0000ff7f00ffff0091",
            "a3ff00ff000000ff00ffff8b00ff000000000028",
            "33050afe000000000000000000000000000000c2",
        ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", "native_diy"),
        ("speed", 0),
        ("speed", 101),
        ("direction", 0),
        ("direction", 3),
        ("return_flag", 1),
        ("palette", []),
        ("palette", [RED] * 9),
    ],
)
def test_accumulation_rejects_values_outside_the_editor_contract(field, value) -> None:
    content = catalogue_template(ACCUMULATION, "template:native:0")
    content[field] = value
    with pytest.raises(EffectError):
        compiler.compile_content(ACCUMULATION, content)


def test_accumulation_cannot_use_another_native_family() -> None:
    content = catalogue_template(ACCUMULATION, "template:native:0")
    with pytest.raises(EffectError):
        compiler.compile_content(NATIVE, content)


@pytest.mark.parametrize(("speed", "direction", "count"), [(1, 1, 1), (100, 2, 8)])
def test_accumulation_editor_boundaries_round_trip(speed, direction, count) -> None:
    content = catalogue_template(ACCUMULATION, "template:native:0")
    content.update(speed=speed, direction=direction, palette=[RED] * count)
    intent = compiler.compile_content(ACCUMULATION, content).intent
    assert isinstance(intent, NativeEffect)
    assert native.content(intent.body, content["family"]) == content
    assert intent.body.upload() == bytes([0x22, speed, direction, 0, count, *RED * count])


def test_saved_preset_cannot_use_scene_or_spatial_routes_after_a_model_change() -> None:
    content = catalogue_template(ACCUMULATION, "template:native:0")
    intent = compiler.compile_content(ACCUMULATION, content).intent
    assert isinstance(intent, NativeEffect)
    with pytest.raises(ValueError, match="no native family"):
        frames(ACCUMULATION, replace(intent, family=255))
    with pytest.raises(ValueError, match="speeds have no writer"):
        frames(ACCUMULATION, replace(intent, speeds=(1,)))
    with pytest.raises(ValueError, match="spatial"):
        frames(ACCUMULATION, replace(intent, spatial=True))
    painted = NativeEffect(bodies.PaintBody((), (0, 0, 0), 100, 1), 254, DIY["family"])
    with pytest.raises(ValueError, match="does not match its family"):
        frames(NATIVE, painted)


def test_native_effect_rejects_an_unsupported_upload_format() -> None:
    content = catalogue_template(ACCUMULATION, "template:native:0")
    intent = compiler.compile_content(ACCUMULATION, content).intent
    assert isinstance(intent, NativeEffect)
    family = ACCUMULATION.native_families[intent.family]
    changed = replace(family, transfer=Transfer.COUNTED)
    with (
        patch.object(type(ACCUMULATION), "native_families", {intent.family: changed}),
        pytest.raises(ValueError, match="no writer"),
    ):
        frames(ACCUMULATION, intent)


@pytest.mark.parametrize("preset_id", [1, 2])
def test_existing_native_template_ids_resolve_through_generic_defaults(preset_id) -> None:
    template_id = f"template:native:{preset_id}"
    assert catalogue_template(NATIVE, template_id) == templates(NATIVE)[template_id]


@pytest.mark.parametrize("template_id", ["template:native:-1", "template:native:01", "template:native:2"])
def test_native_template_lookup_refuses_unlisted_ids(template_id) -> None:
    with pytest.raises(KeyError):
        catalogue_template(ACCUMULATION, template_id)


def test_native_template_lookup_refuses_unavailable_family() -> None:
    model = replace(ACCUMULATION, declarations=())
    with pytest.raises(KeyError):
        catalogue_template(model, "template:native:0")


@pytest.mark.parametrize(("content", "transfer"), [(DIY, 0xA3), (PAINT, 0xA4)])
def test_saved_native_content_builds_named_bodies_on_its_family_route(content, transfer) -> None:
    given = deepcopy(content)
    with pytest.raises(EffectError, match="only from code 254"):
        compiler.compile_content(NATIVE, content, diy_code=42)
    compiled = compiler.compile_content(NATIVE, content)
    sent = frames(NATIVE, compiled.intent)
    assert compiled.signature == "diy:254"
    assert {f[0] for f in sent[:-1]} == {transfer}
    assert sent[-1].hex() == "33050afe000000000000000000000000000000c2"
    assert content == given
    [(end, envelope)] = (uploads if transfer == 0xA3 else word_indexed_uploads)(sent)
    root = schema_root(NATIVE.schema)
    tree = parse(root.UploadBody if transfer == 0xA3 else root.WordIndexedUploadBody, envelope)
    assert tree.subtype == Subtype.native_layers
    assert end == len(sent) - 2


@pytest.mark.parametrize("source", [DIY, PAINT])
def test_unknown_native_layer_survives_saved_replay(source) -> None:
    layer = {"type": "opaque", "kind": 250, "data": "00abff"}
    body = native.decode(NATIVE, {**source, "layers": [layer]})
    restored = native.content(body, source["family"])
    assert restored["layers"] == [layer]
    assert native.decode(NATIVE, restored) == body


@pytest.mark.parametrize(
    ("source", "changes", "reason"),
    [
        (DIY, {"family": 798}, "requires native_paint"),
        (DIY, {"revision": 1}, "format"),
        (DIY, {"opaque": "xyz"}, "hexadecimal"),
        (PAINT, {"opaque": 123}, "hexadecimal"),
        (PAINT, {"layers": [None]}, "mapping"),
        (PAINT, {"layers": DIY["layers"]}, "paint format"),
        (DIY, {"speed_index": 0}, "needs a catalogue scene"),
    ],
)
def test_incompatible_saved_native_fields_are_refused(source, changes, reason) -> None:
    with pytest.raises(EffectError, match=reason):
        compiler.compile_content(NATIVE, {**source, **changes})


@pytest.mark.parametrize("fault", ["family", "point", "coordinates", "layer", "line_flow_without_points"])
def test_invalid_native_content_is_refused_before_any_write(fault) -> None:
    content = deepcopy(PAINT if fault == "point" else DIY)
    if fault == "family":
        content["family"] = 99
    elif fault == "point":
        content["layers"][0]["groups"][0]["indices"] = [NATIVE.lights]
    elif fault == "coordinates":
        content["layers"][0] |= {"kind": 1, "start_x": 128}
    elif fault == "line_flow_without_points":  # the reference builds a line flow from at least one point
        content["layers"][0] |= {"kind": 2, "direction": 0, "random_points": 0, "points": []}
    else:
        content["layers"][0]["type"] = "paint"
    with pytest.raises((ValueError, EffectError)):
        frames(NATIVE, compiler.compile_content(NATIVE, content).intent)


@pytest.mark.parametrize(
    ("layer", "body_type", "expected"),
    [
        (
            {
                "kind": 1,
                "start_x": -128,
                "start_y": 127,
                "width": 10,
                "height": 20,
                "direction": 1,
                "point_1_x": -2,
                "point_1_y": 2,
                "point_2_x": -3,
                "point_2_y": 3,
            },
            bodies.Wire.AreaFlow,
            {"start_x": -128, "point_2_y": 3, "scale_start": 100},
        ),
        (
            {"kind": 2, "direction": 1, "random_points": 2, "points": [0, 255]},
            bodies.Wire.LineFlow,
            {"points": [0, 255], "num_points": 2, "range_end": 100},
        ),
        (
            {"kind": 3, "mode": 2, "laps": 3, "direction": 4},
            bodies.Wire.SpreadGather,
            {"mode": 2, "laps": 3, "style": 1},
        ),
        (
            {"kind": 4, "direction": 1, "angle": 65535},
            bodies.Wire.Rotation,
            {"direction": 1, "angle": 65535, "rebound": 0},
        ),
        (
            {"kind": 5, "led_count": 17, "synchronised": 1},
            bodies.Wire.RandomBreathing,
            {"led_count": 17, "synchronised": 1},
        ),
        (
            {
                "kind": 6,
                "direction": 1,
                "led_count": 17,
                "trail_length": 4,
                "interval_seconds": 2,
                "mode": 3,
            },
            bodies.Wire.Meteor,
            {"led_count": 17, "trail_length": 4, "interval_seconds": 2},
        ),
        (
            {"kind": 7, "block_min": 2, "block_max": 8},
            bodies.Wire.RandomGradient,
            {"block_min": 2, "block_max": 8},
        ),
        ({"kind": 8}, bodies.Wire.SingleParameter, {"mode": 1}),
        ({"kind": 9, "mode": 2}, bodies.Wire.SingleParameter, {"mode": 2}),
        ({"kind": 10, "mode": 3}, bodies.Wire.SingleParameter, {"mode": 3}),
    ],
)
def test_diy_layer_kinds_write_their_named_fields(layer, body_type, expected) -> None:
    content = {
        "kind": "native_diy",
        "family": 797,
        "layers": [{"type": "diy", "speed": 50, "palette": [RED], **layer}],
        "backgrounds": [],
        "background_brightness": 15,
    }
    body = native.decode(NATIVE, content)
    assert isinstance(body, bodies.DiyBody)
    tree = _layers(body.upload())
    decoded = tree.payload.layers[0].body
    assert isinstance(decoded, body_type)
    for name, value in expected.items():
        assert getattr(decoded, name) == value
    assert tree.payload.background_brightness == 15


@pytest.mark.parametrize("field", ["start_x", "start_y", "point_1_x", "point_1_y", "point_2_x", "point_2_y"])
@pytest.mark.parametrize("coordinate", [-129, 128])
def test_diy_signed_coordinates_are_checked(field, coordinate) -> None:
    content = deepcopy(DIY)
    content["layers"] = [
        {
            "type": "diy",
            "kind": 1,
            "speed": 50,
            "palette": [RED],
            "start_x": 0,
            "start_y": 0,
            "width": 1,
            "height": 1,
            "direction": 0,
            "point_1_x": 0,
            "point_1_y": 0,
            "point_2_x": 0,
            "point_2_y": 0,
        }
    ]
    content["layers"][0][field] = coordinate
    with pytest.raises(EffectError, match=field):
        native.decode(NATIVE, content)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", 11),
        ("speed", 101),
        ("palette", []),
        ("palette", [RED] * 9),
    ],
)
def test_invalid_diy_layer_values_are_refused(field, value) -> None:
    content = deepcopy(DIY)
    content["layers"][0][field] = value
    with pytest.raises(EffectError):
        native.decode(NATIVE, content)


def test_type_five_scenes_keep_their_explicit_family_and_selector(tmp_path, monkeypatch, request) -> None:
    folder = tmp_path / NATIVE.product.scene_folder
    folder.mkdir()
    effects = []
    for i, content in enumerate((DIY, PAINT), 1):
        compiled = compiler.compile_content(NATIVE, content)
        assert isinstance(compiled.intent, NativeEffect)
        body = NATIVE.native_families[compiled.intent.family].to_catalogue(compiled.intent.body.upload())
        effects.append(
            {
                "name": f"Native {i}",
                "category_id": 1,
                "scene_id": i,
                "effect_id": i,
                "code": i,
                "scene_type": 5,
                "param": base64.b64encode(body).decode(),
                "diy_effect_codes": [content["family"]],
            }
        )
    effects[0]["speed"] = {"default_index": 1, "layer_speeds": [[65], [85], [100]]}
    (folder / "scenes.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "sku": NATIVE.product.scene_folder.upper(),
                "categories": [{"id": 1, "name": "Scenes"}],
                "effects": effects,
            }
        )
    )
    monkeypatch.setattr(catalogue, "MODELS_DIR", tmp_path)
    for cached in (catalogue.scenes, catalogue.raw_catalogue):
        cached.cache_clear()
        request.addfinalizer(cached.cache_clear)
    model = replace(
        NATIVE,
        declarations=tuple(
            bind_scenes(
                SceneMenu(),
                SceneRoutes.scenes_by_upload(
                    operations=EVERY_SCENE_OPERATION,
                    scene_formats=frozenset({0, 1}),
                    compose=composed_scene,
                    palette_colours=None,
                    confirm_start=False,
                    upload_reply="status",
                    before_write_interval=0.0,
                ),
                confirm=Reports.mode,
                speed_names=(),
                start=Operations.scene_selector,
                edited_start=None,
            )
            if isinstance(item, SceneOffer)
            else item
            for item in NATIVE.declarations
        ),
    )
    assert model.scenes is not None
    for i, transfer in ((1, 0xA3), (2, 0xA4)):
        scene = model.scenes.by_name[f"native {i}"]
        assert scene.scene_type is SceneType.NATIVE and scene.native_family == (DIY if i == 1 else PAINT)["family"]
        sent = frames(model, Scene(f"native {i}"))
        assert sent[0][0] == transfer
        assert sent[-1][2:5] == bytes([4, i, 0])
        content = deepcopy(DIY if i == 1 else PAINT)
        content["template"] = {"scene_id": i, "effect_id": i}
        for identity in (i, {"scene_id": 99, "effect_id": 99}, {"scene_id": 3 - i, "effect_id": 3 - i}):
            with pytest.raises(EffectError, match="native scene identity"):
                compiler.compile_content(model, {**content, "template": identity})
        if i == 1:
            content["speed_index"] = 1
        with pytest.raises(EffectError, match="do not take a DIY destination"):
            compiler.compile_content(model, content, diy_code=42)
        saved = compiler.compile_content(model, content)
        assert saved.signature == f"scene:{i}" and frames(model, saved.intent) == sent
        if i == 1:
            [(_end, envelope)] = uploads(sent)
            tree = parse(schema_root(model.schema).UploadBody, envelope)
            assert _layers(tree.body).payload.layers[0].body.speed == 85
            content["speed_index"] = 0
            [(_end, envelope)] = uploads(frames(model, compiler.compile_content(model, content).intent))
            tree = parse(schema_root(model.schema).UploadBody, envelope)
            assert _layers(tree.body).payload.layers[0].body.speed == 65


def test_a_lamp_plays_its_native_scenes_without_taking_authored_content() -> None:
    full = resolve_for(lamps.NATIVE, firmware="1.00.41", hardware="1.04.03", protocol="1/3")
    expected = frames(full, Scene("graffiti"))
    with patch.object(type(full), "effects", {}):
        assert frames(full, Scene("graffiti")) == expected
        assert "advanced" not in supported_categories(full)
    assert "effects" not in supported_categories(full)
    assert "advanced" not in supported_categories(full)
    assert "multi_layered" not in supported_categories(full)  # no multi-layered template uses a family it runs
    studio = projection.catalogue(full)
    assert studio["custom_kinds"] == ["static_rgb"]
    assert studio["layered"] is None
