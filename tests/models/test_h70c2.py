from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_COMBINED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from tests.e2e.test_studio import compact_live_status
from tests.identified import resolve_for
from tests.studio_client import live


def _at(firmware: str) -> Resolved:
    return resolve_for(MODELS["H70C2"], firmware=firmware, hardware="1.00.00", protocol="1/1")


def test_extended_music_modes_start_at_firmware_1_00_09() -> None:
    before_model = _at("1.00.08")
    after_model = _at("1.00.09")
    assert before_model.music is not None and after_model.music is not None
    before = {mode.slug for mode in before_model.music.modes}
    after = {mode.slug for mode in after_model.music.modes}

    assert "sprawl" not in before and "graffiti" not in before
    assert {"sprawl", "graffiti"} <= after


@pytest.mark.parametrize("firmware", ["1.00.08", "1.00.09"])
def test_only_new_music_programmes_accept_sensitivity_selectors(firmware: str) -> None:
    model = _at(firmware)
    assert model.music is not None
    for mode in model.music.modes:
        full = MusicIntent(mode.slug, sensitivity=42)
        edit = replace(full, sensitivity_only=True)
        if mode.slug in {"energetic", "rhythm", "spectrum", "rolling"}:
            with pytest.raises(ValueError, match="no sensitivity-only selector"):
                frames(model, edit)
        else:
            launch = frames(model, full)
            assert any(frame[0] == 0xA3 for frame in launch)
            sent = frames(model, edit)
            assert sent == [launch[-1]]
            assert sent[0][:5] == bytes((0x33, 0x05, 0x13, int(mode.code), 42))


@pytest.mark.parametrize("lamp", ["H70C2"], indirect=True)
async def test_live_separation_reuses_only_a_current_unchanged_body(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H70C2")
    client = await hass_ws_client(hass)
    content = music_template(entry.runtime_data.resolved, "separation")

    async def preview(sequence: int) -> list[bytes]:
        content["sensitivity"] = 40 + sequence
        mark = len(lamp.written)
        assert (await live(client, entry, sequence, content))["success"]
        assert (await compact_live_status(hass))["phase"] == "confirmed"
        return [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]

    assert any(frame[0] == 0xA3 for frame in await preview(1))
    assert [frame[:5] for frame in await preview(2)] == [bytes.fromhex("33 05 13 32 2a")]
    content["parameters"]["gradient"] = True
    assert (await preview(3))[-2][11:14] == bytes((3, 1, 98))
    lamp.clients[-1].lost(lamp.clients[-1])
    await hass.async_block_till_done()
    assert any(frame[0] == 0xA3 for frame in await preview(4))


def test_extended_palette_families_start_at_firmware_1_00_14() -> None:
    before_model = _at("1.00.13")
    after_model = _at("1.00.14")
    assert before_model.palette is not None and after_model.palette is not None
    before = {family.code for family in before_model.palette.families}
    after = {family.code: family for family in after_model.palette.families}

    assert not {138, 139, 140} & before
    assert {138, 139, 140} <= after.keys()


@pytest.mark.parametrize(("firmware", "family", "variant"), [("1.00.13", 0, 0), ("1.00.14", 140, 0)])
def test_basic_palette_accepts_zero_speed(firmware: str, family: int, variant: int) -> None:
    model = _at(firmware)
    content = {"kind": PALETTE_KIND, "family": family, "variant": variant, "speed": 0, "palette": [[255, 0, 0]]}
    assert frames(model, compile_content(model, content, diy_code=37).intent)[-1][:5] == bytes.fromhex("33050a2500")


@pytest.mark.parametrize(("family", "variant"), [(138, 9), (139, 10)])
def test_extended_directions_require_positive_speed_and_basic_mode(family: int, variant: int) -> None:
    model = _at("1.00.14")
    pair = {"family": family, "variant": variant}
    basic = {"kind": PALETTE_KIND, **pair, "speed": 0, "palette": [[255, 0, 0]]}
    with pytest.raises(EffectError, match="speed"):
        compile_content(model, basic, diy_code=37)
    mixed = {"kind": PALETTE_COMBINED_KIND, "effects": [pair], "speed": 50, "palette": [[255, 0, 0]]}
    with pytest.raises(EffectError, match="not in the catalogue"):
        compile_content(model, mixed, diy_code=37)


def test_extended_palette_families_compile_for_h70c2() -> None:
    model = _at("1.00.14")

    for family, variant in ((138, 9), (139, 10), (140, 0)):
        content = {
            "kind": PALETTE_KIND,
            "family": family,
            "variant": variant,
            "speed": 50,
            "palette": [[255, 0, 0]],
        }
        assert frames(model, compile_content(model, content, diy_code=37).intent)[-1][:5] == bytes.fromhex("33050a2500")


def test_strike_sends_its_brightness_limits_and_no_variant() -> None:
    content = {"kind": PALETTE_KIND, "family": 140, "variant": 0, "speed": 50, "palette": [[255, 0, 0]]}
    sent = frames(_at("1.00.14"), compile_content(_at("1.00.14"), content, diy_code=37).intent)
    assert sent[0][4:13] == bytes.fromhex("048c3203ff00001450")


@pytest.mark.parametrize("slot", [None, 800])
def test_paint_always_starts_as_number_800(slot: int | None) -> None:
    model = _at("1.00.14")
    content = _paint()
    sent = frames(model, compile_content(model, content, diy_code=slot).intent)
    assert sent[0][:1] == b"\xa3" and sent[-1][:5] == bytes.fromhex("33050a2003")


def test_paint_refuses_another_slot() -> None:
    model = _at("1.00.14")
    content = _paint()
    with pytest.raises(EffectError, match="code 800"):
        compile_content(model, content, diy_code=37)


def _paint() -> dict:
    segments = [[255, 0, 0]] + [None] * 199
    return {"kind": PAINTED_KIND, "effect": "clockwise", "speed": 50, "brightness": 100, "segments": segments}
