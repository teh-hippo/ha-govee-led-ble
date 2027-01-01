"""Normal templates have their own scene, identity grant and upload acknowledgement."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind, QuantitySelection, Register
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import read_selection
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import LayeredEffect, SetRegister, frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, heard
from tests.identified import protocol_ids, resolve_for

MODEL = MODELS["H6117"]
STRIP = MODELS["H61F5"]


@pytest.mark.parametrize(
    ("firmware", "hardware", "protocol", "templates", "uploads"),
    [
        (None, None, None, False, False),
        ("1.04.00", "1.00.01", (2, 1), False, False),
        ("1.03.99", "1.00.02", (1, 1), False, False),
        ("1.03.99", "1.00.02", (2, 1), True, False),
        ("1.04.00", "1.00.02", (1, 1), True, True),
    ],
)
def test_normal_templates_and_ble_scene_uploads_have_distinct_grants(firmware, hardware, protocol, templates, uploads):
    model = resolve_for(
        MODEL, firmware=firmware, hardware=hardware, protocol=f"{protocol[0]}/{protocol[1]}" if protocol else None
    )
    assert bool(model.layered_presets) == (EffectKind.LAYERED in model.effects) == templates
    assert model.scenes is not None and model.scenes.uploads == uploads


@pytest.mark.parametrize("sku", ["H6102", "H6117", "H6125", "H6127", "H61E5", "H61F5"])
def test_normal_variants_keep_their_layers_but_change_start_after_saving(sku: str) -> None:
    base = MODELS[sku]
    if sku == "H6127":
        model = resolve_for(base, firmware="1.04.00", hardware="1.00.02", protocol="1/1")
    else:
        model = resolve_for(
            base,
            firmware="1.06.10",
            hardware="1.00.05",
            protocol=max(base.protocols),
            lights=resolve_for(base).lights or 80,
        )
    for variant, selector in enumerate((501, 501, 502, 503, 503, 504, 504, 505, 506, 506, 506, 507, 507), 20):
        content = layered_template(model, variant)
        draft = compile_content(model, content, draft=True)
        saved = compile_content(model, content)
        assert draft.mode == ("scene", 2002)
        assert saved.mode == ("scene", selector)
        upload = frames(model, draft.intent)[:-1]
        assert upload == frames(model, saved.intent)[:-1]
        if variant in (20, 21):
            assert upload[4][3:6] == bytes((2, 30, 10))  # Third layer: random selection.


def test_retitled_template_settings_keep_the_keys_effects_were_saved_with() -> None:
    model = resolve_for(MODEL, firmware="1.04.00", hardware="1.00.02", protocol="1/1")
    content = layered_template(model, 20)
    started = frames(model, compile_content(model, content).intent)
    content["template"]["settings"] = {
        "Colours": [[255, 0, 0], [255, 127, 0], [255, 255, 0], [0, 255, 0], [0, 0, 255], [0, 255, 255], [139, 0, 255]],
        "Background": [[0, 0, 255]],
        "Speed": 250,
        "Brightness": [25, 255],
    }
    assert frames(model, compile_content(model, content).intent) == started
    shown = catalogue(model)["layered"]["templates"][0]["settings"]
    assert [(setting["key"], setting["label"]) for setting in shown] == [
        ("Colours", "Embellishment color"),
        ("Background", "Background color"),
        ("Speed", "Speed"),
        ("Brightness", "Relative brightness interval"),
    ]


@pytest.mark.parametrize(("variant", "widths"), [(28, (99, 1)), (29, (99, 1)), (30, (49, 49))])
@pytest.mark.parametrize("draft", [False, True])
def test_bloom_reapplies_saved_edits_at_the_current_light_count(
    variant: int, widths: tuple[int, int], draft: bool
) -> None:
    fifty_lights = resolve_for(
        STRIP, firmware="1.06.10", hardware="1.00.05", protocol=str(max(protocol_ids(STRIP))), lights=50
    )
    current = resolve_for(
        STRIP, firmware="1.06.10", hardware="1.00.05", protocol=str(max(protocol_ids(STRIP))), lights=99
    )
    content = layered_template(fifty_lights, variant)
    content["template"]["settings"]["Moving colours"] = [[7, 7, 7], [8, 8, 8]]
    before = json.dumps(content)
    compiled = compile_content(current, content, draft=draft)
    assert compiled.mode == ("scene", 2002 if draft else 506)
    assert isinstance(compiled.intent, LayeredEffect)
    assert (7, 7, 7) in compiled.intent.layers[2].palette
    assert tuple(layer.selection for layer in compiled.intent.layers[2:]) == tuple(
        QuantitySelection(width, continuous=True) for width in widths
    )
    assert json.dumps(content) == before


def test_ordered_normal_templates_upload_their_records_then_select_the_scene() -> None:
    model = resolve_for(MODEL, firmware="1.04.00", hardware="1.00.02", protocol="1/1")
    assert [preset.preset_id for preset in model.layered_presets] == list(range(20, 33))
    assert [preset.name for preset in model.layered_presets] == [
        "Brilliant1",
        "Brilliant2",
        "Colorful starry sky",
        "Colorful meteor1",
        "Colorful meteor2",
        "Colorful meteor shower1",
        "Colorful meteor shower2",
        "Sparkle",
        "Bloom1",
        "Bloom2",
        "Bloom3",
        "Stack1",
        "Stack2",
    ]
    counts = (3, 3, 2, 1, 1, 3, 3, 2, 4, 4, 4, 2, 2)
    for preset, count in zip(model.layered_presets, counts, strict=True):
        content = layered_template(model, preset.preset_id)
        intent = compile_content(model, content, draft=True).intent
        assert isinstance(intent, LayeredEffect)
        if preset.preset_id in (20, 21):
            expected = [50, 50, 50] if preset.preset_id == 20 else [0, 10, 10]
            assert [layer.colour_retention for layer in intent.layers] == expected
        packets = frames(model, intent)
        assert packets[-1] == bytes.fromhex("330504d2070000000000000000000000000000e7")
        upload = packets[:-1]
        assert upload[0][:6] == bytes((0xA3, 0, 1, len(upload), 2, count))
        assert [packet[:2] for packet in upload[1:-1]] == [bytes((0xA3, i)) for i in range(1, len(upload) - 1)]
        assert upload[-1][:2] == b"\xa3\xff"
        body = upload[0][5:19] + b"".join(packet[2:19] for packet in upload[1:])
        offset = 1
        for _ in range(count):
            assert body[offset] > 0
            offset += 1 + body[offset]
        assert 0 <= len(body) - offset <= 17
        assert not any(body[offset:])


@pytest.mark.parametrize("lamp", [MODEL.sku, "H6125"], indirect=True)
async def test_refused_normal_template_upload_does_not_start_the_scene(hass, lamp) -> None:
    lamp.layered_reply_prefix = 0
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        model = device.identity.current
        intent = compile_content(model, layered_template(model, 20)).intent
        lamp.uploads = "refused"
        lamp.written.clear()
        with pytest.raises(RejectedError):
            await device.submit(intent)
        assert lamp.written[-1][:2] == b"\xa3\xff"
        assert not any(packet.startswith(b"\x33\x05\x04") for packet in lamp.written)
    finally:
        await device.link.release()


def test_replay_pre_extraction_stored_layers() -> None:
    stored = json.loads((Path(__file__).parent / "fixtures" / "h6117_saved_layered.json").read_text())
    model = resolve_for(MODEL, firmware="1.06.10", hardware="1.00.05", protocol="1/1")
    packets = frames(model, compile_content(model, stored).intent)
    assert packets[-1][:5] == bytes.fromhex("33 05 04 f7 01")
    original = b"".join(packets[:-1]) + bytes.fromhex("330504d2070000000000000000000000000000e7")
    assert sha256(original).hexdigest() == "dc1c5f213e4d4a012a99c145de7e85023b1ce3ad1fa257ca446f1009f47e1e23"


@pytest.mark.parametrize("lamp", [MODEL.sku, "H6125", STRIP.sku], indirect=True)
async def test_strip_saved_templates_confirm_by_family_after_upload(hass, lamp) -> None:
    lamp.layered_reply_prefix = 1
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        model = device.identity.current
        for template, selector in enumerate((501, 501, 502, 503, 503, 504, 504, 505, 506, 506, 506, 507, 507), 20):
            lamp.written.clear()
            intent = compile_content(model, layered_template(model, template)).intent
            assert await device.submit(intent)
            selector_frame = b"\x33\x05\x04" + selector.to_bytes(2, "little")
            assert lamp.written[0][0] == 0xA3
            assert [frame[:5] for frame in lamp.written if frame.startswith(b"\x33\x05")] == [selector_frame]
            assert any(frame.startswith(b"\xaa\x05\x01") for frame in lamp.written)
            assert device.state.field("mode").observed == ("scene", selector)
            assert device.state.field("mode").confirmed
        lamp.ignore_writes = True
        assert not await device.submit(compile_content(model, layered_template(model, 20)).intent)
        assert not device.state.field("mode").confirmed
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [STRIP.sku], indirect=True)
async def test_strip_gradual_requires_fresh_ble_readback(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, STRIP))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        lamp.written.clear()
        assert await device.submit(SetRegister(Register.GRADUAL, 1))
        assert [packet[:3] for packet in lamp.written if packet[1] == 0xA3] == [b"\x33\xa3\x01", b"\xaa\xa3\x00"]
        assert device.state.field("gradual").observed == 1
        lamp.ignore_writes = True
        assert not await device.submit(SetRegister(Register.GRADUAL, 0))
        assert not device.state.field("gradual").confirmed
    finally:
        await device.link.release()


def test_a_template_and_a_built_effect_are_sent_as_stated() -> None:
    model = resolve_for(MODELS["H61E5"], firmware="1.06.10", hardware="1.00.05", protocol="1/1", lights=36)
    content = layered_template(model, 20)
    content["template"]["settings"]["Speed"] = 99
    edited = compile_content(model, content).intent
    assert isinstance(edited, LayeredEffect)
    layers = [preset_layer_content(layer) for layer in model.layered_presets[0].layers]
    layers[0]["selection"]["param_1"] = 200
    raw = compile_content(model, {"kind": "layered", "preset_id": 20, "layers": layers}).intent
    built = compile_content(model, {"kind": "layered", "layers": layers}, diy_code=37).intent
    assert isinstance(raw, LayeredEffect) and raw.layers[0].selection == read_selection(
        bytes(layers[0]["selection"][key] for key in ("type", "param_1", "param_2"))
    )
    assert frames(model, raw)[:-1] == frames(model, built)[:-1]
