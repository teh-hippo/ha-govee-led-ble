"""Normal templates have their own scene, identity grant and upload acknowledgement."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.h61f5 import MODEL as STRIP
from custom_components.ha_govee_led_ble.models.h6117 import MODEL
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind, QuantitySelection, Register, resolve
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import LayeredEffect, SetRegister, frames
from tests.fake_lamp import ADDRESS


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
    model = resolve(MODEL, firmware, hardware, protocol)
    assert bool(model.layered_presets) == (EffectKind.LAYERED in model.effects) == templates
    assert model.scenes is not None and model.scenes.uploads == uploads


@pytest.mark.parametrize(
    "sku", ["H6102", "H6117", "H6125", "H6127", "H612A", "H617C", "H617E", "H617F", "H61E5", "H61F5"]
)
def test_normal_variants_keep_their_layers_but_change_start_after_saving(sku: str) -> None:
    base = MODELS[sku]
    if sku == "H6127":
        model = resolve(base, "1.04.00", "1.00.02", (1, 1))
    else:
        model = resolve(base, "1.06.10", "1.00.05", max(base.identity.protocol_ids), lights=base.lights or 80)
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


@pytest.mark.parametrize(("variant", "widths"), [(28, (275, 1)), (29, (275, 1)), (30, (137, 137))])
@pytest.mark.parametrize("draft", [False, True])
def test_bloom_reapplies_saved_edits_at_the_current_light_count(
    variant: int, widths: tuple[int, int], draft: bool
) -> None:
    original = resolve(STRIP, "1.06.10", "1.00.05", max(STRIP.identity.protocol_ids), lights=50)
    current = resolve(STRIP, "1.06.10", "1.00.05", max(STRIP.identity.protocol_ids), lights=275)
    content = layered_template(original, variant)
    content["layers"][2]["colour_speed"] = 73
    content["layers"][2]["selection"]["type"] = 2
    before = json.dumps(content)
    compiled = compile_content(current, content, draft=draft)
    assert compiled.mode == ("scene", 2002 if draft else 506)
    assert isinstance(compiled.intent, LayeredEffect)
    assert compiled.intent.layers[2].colour_speed == 73
    assert tuple(layer.selection for layer in compiled.intent.layers[2:]) == tuple(
        QuantitySelection(width, continuous=True) for width in widths
    )
    assert json.dumps(content) == before


def test_ordered_normal_templates_upload_their_records_then_select_the_scene() -> None:
    model = resolve(MODEL, "1.04.00", "1.00.02", (1, 1))
    assert [preset.preset_id for preset in model.layered_presets] == list(range(20, 33))
    assert [preset.name for preset in model.layered_presets] == [
        "Brilliant / Colorful 1",
        "Brilliant / Colorful 2",
        "Colorful Sky",
        "Meteor 1",
        "Meteor 2",
        "Meteor Shower 1",
        "Meteor Shower 2",
        "Shine",
        "Bloom 1",
        "Bloom 2",
        "Bloom 3",
        "Stack 1",
        "Stack 2",
    ]
    wire = bytearray()
    for preset in model.layered_presets:
        content = layered_template(model, preset.preset_id)
        packets = frames(model, compile_content(model, content, draft=True).intent)
        assert packets[-1] == bytes.fromhex("330504d2070000000000000000000000000000e7")
        wire.extend(b"".join(packets))
    assert sha256(wire).hexdigest() == "0031482377b959ac6b2f332cdd47f12070dd57ea0ad4ebcc9a55c1d9a1ced239"


@pytest.mark.parametrize("lamp", [MODEL.sku, "H6125"], indirect=True)
async def test_refused_normal_template_upload_does_not_start_the_scene(hass, lamp) -> None:
    lamp.layered_reply_prefix = 0
    device = Device(hass, ADDRESS, lamp.speaks.model)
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
        await device.release()


def test_replay_pre_extraction_stored_layers() -> None:
    stored = json.loads((Path(__file__).parent / "fixtures" / "h6117_saved_layered.json").read_text())
    model = resolve(MODEL, "1.06.10", "1.00.05", (10, 1))
    packets = frames(model, compile_content(model, stored).intent)
    assert packets[-1][:5] == bytes.fromhex("33 05 04 f7 01")
    original = b"".join(packets[:-1]) + bytes.fromhex("330504d2070000000000000000000000000000e7")
    assert sha256(original).hexdigest() == "dc1c5f213e4d4a012a99c145de7e85023b1ce3ad1fa257ca446f1009f47e1e23"


@pytest.mark.parametrize("lamp", [MODEL.sku, "H6125", STRIP.sku], indirect=True)
async def test_strip_saved_templates_confirm_by_family_after_upload(hass, lamp) -> None:
    lamp.layered_reply_prefix = 1
    device = Device(hass, ADDRESS, lamp.speaks.model)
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
        await device.release()


@pytest.mark.parametrize("lamp", [STRIP.sku], indirect=True)
async def test_strip_gradual_requires_fresh_ble_readback(hass, lamp) -> None:
    device = Device(hass, ADDRESS, STRIP)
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
        await device.release()
