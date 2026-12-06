"""Native saved content uses its declared family, with named bodies and acknowledged starts."""

import base64
import json
from copy import deepcopy
from dataclasses import replace
from typing import Any
from unittest.mock import patch

import pytest

from custom_components.ha_govee_led_ble.effect_names import supported_categories
from custom_components.ha_govee_led_ble.effects import compiler
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models import catalogue
from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.h60a6 import MODEL as H60A6
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Cap, Scenes, resolve
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import a4_uploads, uploads
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import NativeEffect, Scene, frames
from tests.fake_lamp import ADDRESS, Speaks
from tests.lamps import NATIVE

RED = [255, 0, 0]
DIY: dict[str, Any] = {
    "kind": "native_effect",
    "model": NATIVE.sku,
    "family": 1,
    "layers": [{"type": "diy", "kind": 8, "speed": 50, "palette": [RED], "parameter": 1}],
    "backgrounds": [RED],
    "background_flag": 15,
}
PAINT: dict[str, Any] = {
    "kind": "native_effect",
    "model": NATIVE.sku,
    "family": 2,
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
FACTS = {
    "catalogue": {
        "workflows": [{"content_kind": "native_effect"}],
        "templates": [],
        "limits": {"palette_min": 1, "palette_max": 8},
    },
    "diy_selectors": {},
}
LAMP = pytest.mark.parametrize(
    "lamp",
    [Speaks(NATIVE, "ihoment_HNATIVE_EEFF", b"1.00.00", b"1.00.00", "segments", 3, native=True)],
    indirect=True,
)


@pytest.fixture(autouse=True)
def _registered():
    with patch.dict(MODELS, {NATIVE.sku: NATIVE}), patch.object(compiler, "facts", return_value=FACTS):
        yield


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
    [(end, envelope)] = (uploads if transfer == 0xA3 else a4_uploads)(sent)
    root = schema_root(NATIVE.schema)
    tree = parse(root.UploadBody if transfer == 0xA3 else root.A4UploadBody, envelope)
    assert tree.subtype == native_bodies.SUBTYPE
    assert end == len(sent) - 2


@pytest.mark.parametrize("fault", ["model", "family", "point", "parameters", "layer", "line_flow_without_points"])
def test_invalid_native_content_is_refused_before_any_write(fault) -> None:
    content = deepcopy(PAINT if fault == "point" else DIY)
    if fault == "model":
        content["model"] = "OTHER"
    elif fault == "family":
        content["family"] = 99
    elif fault == "point":
        content["layers"][0]["groups"][0]["indices"] = [NATIVE.lights]
    elif fault == "parameters":
        content["layers"][0] |= {"kind": 1, "parameters": "00"}
    elif fault == "line_flow_without_points":  # the reference builds a line flow from at least one point
        content["layers"][0] |= {"kind": 2, "points": [], "parameters": "0000000000"}
    else:
        content["layers"][0]["type"] = "paint"
    with pytest.raises((ValueError, EffectError)):
        frames(NATIVE, compiler.compile_content(NATIVE, content).intent)


@LAMP
@pytest.mark.parametrize("content", [DIY, PAINT])
@pytest.mark.parametrize("verdict", ["accepted", "refused", "unanswered"])
async def test_the_start_waits_for_the_upload_verdict(hass, lamp, content, verdict) -> None:
    model = replace(NATIVE, pacing=replace(NATIVE.pacing, reply=0.01))
    device = Device(hass, ADDRESS, model)
    await device.refresh()
    lamp.uploads = verdict
    before = len(lamp.written)
    intent = compiler.compile_content(model, content).intent
    if verdict == "accepted":
        await device.submit(intent)
        assert device.state.field("mode").observed == ("diy", 254)
    else:
        with pytest.raises(RejectedError if verdict == "refused" else UnansweredError):
            await device.submit(intent)
    writes = lamp.written[before:]
    assert any(f[:3] == bytes([0x33, 0x05, 0x0A]) for f in writes) == (verdict == "accepted")
    await device.release()


def test_type_five_scenes_keep_their_explicit_family_and_selector(tmp_path, monkeypatch) -> None:
    folder = tmp_path / NATIVE.folder
    folder.mkdir()
    effects = []
    for i, content in enumerate((DIY, PAINT), 1):
        compiled = compiler.compile_content(NATIVE, content)
        assert isinstance(compiled.intent, NativeEffect)
        body = native_bodies.encode(compiled.intent.body)
        effects.append(
            {
                "name": f"Native {i}",
                "category_id": 1,
                "scene_id": i,
                "effect_id": i,
                "code": i,
                "scene_type": 5,
                "param": base64.b64encode(body).decode(),
                "diy_effect_codes": [i],
            }
        )
    effects[0]["speed"] = {"default_index": 1, "layer_speeds": [[65], [85], [100]]}
    (folder / "scenes.json").write_text(
        json.dumps(
            {"schema_version": 1, "sku": NATIVE.sku, "categories": [{"id": 1, "name": "Scenes"}], "effects": effects}
        )
    )
    monkeypatch.setattr(catalogue, "MODELS_DIR", tmp_path)
    model = replace(NATIVE, scenes=Scenes(NATIVE.folder, frozenset({0})), caps=NATIVE.caps | {Cap.SCENE})
    assert model.scenes is not None
    for i, transfer in ((1, 0xA3), (2, 0xA4)):
        scene = model.scenes.by_name.scenes[f"native {i}"]
        assert scene.scene_type is SceneType.NATIVE and scene.native_family == i
        sent = frames(model, Scene(f"native {i}"))
        assert sent[0][0] == transfer
        assert sent[-1][2:5] == bytes([4, i, 0])
        content = deepcopy(DIY if i == 1 else PAINT)
        content["template"] = {"sku": NATIVE.sku, "scene_id": i, "effect_id": i}
        if i == 1:
            content["speed_index"] = 1
        with pytest.raises(EffectError, match="do not take a DIY destination"):
            compiler.compile_content(model, content, diy_code=42)
        saved = compiler.compile_content(model, content)
        assert saved.signature == f"scene:{i}" and frames(model, saved.intent) == sent
        if i == 1:
            [(_end, envelope)] = uploads(sent)
            tree = parse(schema_root(model.schema).UploadBody, envelope)
            assert tree.body.payload.layers[0].body.speed == 85
            content["speed_index"] = 0
            [(_end, envelope)] = uploads(frames(model, compiler.compile_content(model, content).intent))
            tree = parse(schema_root(model.schema).UploadBody, envelope)
            assert tree.body.payload.layers[0].body.speed == 65
    catalogue.catalogue.cache_clear()
    catalogue.scenes.cache_clear()
    catalogue.raw_catalogue.cache_clear()


def test_a_lamp_plays_its_native_scenes_without_taking_authored_content() -> None:
    full = resolve(H60A6, "1.00.41", "1.04.03", (1, 3))
    scenes_only = replace(full, effects={})
    assert frames(scenes_only, Scene("graffiti")) == frames(full, Scene("graffiti"))
    assert "advanced" not in supported_categories(scenes_only)
    assert {"effects", "advanced"} <= set(supported_categories(full))
    assert "multi_layered" not in supported_categories(full)  # no multi-layered template uses a family it runs
