"""H1AB2 template and accumulation uploads."""

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import (
    layered_template,
    native_template,
    native_template_id,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import QuantitySelection, layered_effect_body
from custom_components.ha_govee_led_ble.runtime.intents import LayeredEffect, frames
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H1AB2"])
_RAINBOW = "ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff"


def _layers(preset_id: int):
    intent = compile_content(MODEL, layered_template(MODEL, preset_id)).intent
    assert isinstance(intent, LayeredEffect)
    return intent.layers


def test_sparkle_uploads_the_rainbow_at_its_editor_speed() -> None:
    assert layered_effect_body(_layers(15)) == bytes.fromhex(
        f"02 2c 00 02 0a05 02 01 ff0003c80101 01 c80107 {_RAINBOW} 0000c8 0000ef00"
        "1a 00 00 0001 00 01 141400001414 00 001401 0000ff 000080 00008000"
    )


def test_meteor_shower_deals_the_rainbow_across_its_first_three_layers() -> None:
    assert [bytes(channel for colour in layer.palette for channel in colour).hex() for layer in _layers(16)] == [
        "ff000000ff008b00ff",
        "ff7f000000ff",
        "ffff0000ffff",
        "00ff00ff7f00",
        "0000ff8b00ff",
    ]


def test_accumulation_presets_upload_the_rainbow_with_and_without_return() -> None:
    for preset, returning in zip(MODEL.native_presets, ("00", "01"), strict=True):
        content = native_template(MODEL, native_template_id(MODEL, preset))
        first, last, start = frames(MODEL, compile_content(MODEL, content).intent)
        body = first[5:19] + last[2:19]
        assert first[:5] == bytes.fromhex("a300010258")
        assert body == bytes.fromhex(f"223201{returning}07 {_RAINBOW}").ljust(len(body), b"\0")
        assert start[:5] == bytes.fromhex("33050afe00")


def test_meteor_shower_settings_change_only_the_first_three_meteors() -> None:
    model = resolve_for(MODELS["H1AB2"], lights=40)
    content = layered_template(model, 16)
    before = compile_content(model, content).intent
    content["template"]["settings"].update(Speed=210, Direction="Anticlockwise")
    after = compile_content(model, content).intent
    assert isinstance(before, LayeredEffect) and isinstance(after, LayeredEffect)
    assert [layer.selection for layer in before.layers] == [QuantitySelection(8, continuous=False)] * 3 + [
        QuantitySelection(1, continuous=False)
    ] * 2
    assert [layer.applied_area & 0x0F for layer in after.layers] == [9, 5, 2, 6, 8]
    assert [layer.movements[1].speed for layer in after.layers] == [210] * 3 + [252] * 2
    assert after.layers[3:] == before.layers[3:]
