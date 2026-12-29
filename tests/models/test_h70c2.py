from dataclasses import replace
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND, PALETTE_COMBINED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template, music_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX, uploads
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, SetOwn, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.e2e.test_studio import compact_live_status
from tests.frames import frame
from tests.identified import resolve_for
from tests.studio_client import live


def _at(firmware: str) -> Resolved:
    return resolve_for(MODELS["H70C2"], firmware=firmware, hardware="1.00.00", protocol="1/1")


def test_sprawl_and_graffiti_start_at_firmware_1_00_09() -> None:
    before_model = _at("1.00.08")
    after_model = _at("1.00.09")
    assert before_model.music is not None and after_model.music is not None
    before = {mode.slug for mode in before_model.music.modes}
    after = {mode.slug for mode in after_model.music.modes}

    assert "sprawl" not in before and "graffiti" not in before
    assert {"sprawl", "graffiti"} <= after


def test_sprawl_starts_from_the_bottom_by_default() -> None:
    model = _at("1.00.14")
    sent = frames(model, compile_content(model, music_template(model, "sprawl")).intent)

    assert sent[2].startswith(bytes.fromhex("a3ff0000ff00ffff8b00ff02"))


@pytest.mark.parametrize("firmware", ["1.00.08", "1.00.09"])
def test_only_new_music_programmes_accept_sensitivity_selectors(firmware: str) -> None:
    model = _at(firmware)
    assert model.music is not None
    for mode in model.music.modes:
        full = MusicIntent(mode.slug, sensitivity=42)
        edit = replace(full, sensitivity_only=True)
        if mode.slug in {"rhythm", "spectrum", "rolling"}:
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


@pytest.mark.parametrize(("firmware", "family", "style"), [("1.00.13", 0, 0), ("1.00.14", 140, 0)])
def test_basic_palette_accepts_zero_speed(firmware: str, family: int, style: int) -> None:
    model = _at(firmware)
    content = {"kind": PALETTE_KIND, "family": family, "style": style, "speed": 0, "palette": [[255, 0, 0]]}
    assert frames(model, compile_content(model, content, diy_code=37).intent)[-1][:5] == bytes.fromhex("33050a2500")


@pytest.mark.parametrize(("family", "style"), [(138, 9), (139, 10)])
def test_extended_directions_require_positive_speed_and_basic_mode(family: int, style: int) -> None:
    model = _at("1.00.14")
    pair = {"family": family, "style": style}
    basic = {"kind": PALETTE_KIND, **pair, "speed": 0, "palette": [[255, 0, 0]]}
    with pytest.raises(EffectError, match="speed"):
        compile_content(model, basic, diy_code=37)
    mixed = {"kind": PALETTE_COMBINED_KIND, "effects": [pair], "speed": 50, "palette": [[255, 0, 0]]}
    with pytest.raises(EffectError, match="not in the catalogue"):
        compile_content(model, mixed, diy_code=37)


def test_extended_palette_families_compile_for_h70c2() -> None:
    model = _at("1.00.14")

    for family, style in ((138, 9), (139, 10), (140, 0)):
        content = {
            "kind": PALETTE_KIND,
            "family": family,
            "style": style,
            "speed": 50,
            "palette": [[255, 0, 0]],
        }
        assert frames(model, compile_content(model, content, diy_code=37).intent)[-1][:5] == bytes.fromhex("33050a2500")


def test_strike_sends_its_brightness_limits_and_no_variant() -> None:
    content = {"kind": PALETTE_KIND, "family": 140, "style": 0, "speed": 50, "palette": [[255, 0, 0]]}
    sent = frames(_at("1.00.14"), compile_content(_at("1.00.14"), content, diy_code=37).intent)
    assert sent[0][4:13] == bytes.fromhex("048c3203ff00001450")


@pytest.mark.parametrize("slot", [None, 800])
def test_paint_always_starts_as_number_800(slot: int | None) -> None:
    model = _at("1.00.14")
    content = _paint()
    sent = frames(model, compile_content(model, content, diy_code=slot).intent)
    assert sent[0][:1] == b"\xa3" and sent[-1][:5] == bytes.fromhex("33050a2003")


def test_meteor_shower_spreads_colours_and_lights_over_its_layers() -> None:
    model = _at("1.00.14")
    content = layered_template(model, 24)
    content["template"]["settings"].update(
        Colours=[[10, 20, 30], [40, 50, 60], [70, 80, 90], [100, 110, 120]], Speed=201
    )
    expected = bytes.fromhex(
        "010602031d200100280201ff0a0200000000fa64020a141e646e780000fa1001c900"
        "1a240100280201ff0a0200000000fa640128323c0000fa1001c900"
        "1a270100280201ff0a0200000000fa640146505a0000fa1001c900"
    )

    _, body = next(uploads(frames(model, compile_content(model, content).intent)))

    assert body[: len(expected)] == expected and not any(body[len(expected) :])


@pytest.mark.parametrize(
    ("preset_id", "direction", "sent"),
    [
        (23, "Anticlockwise", ["2c2901000a0201ff0a00", "0000fa1201fd"]),
        (24, "Anticlockwise", ["290100280201ff0a00", "250100280201ff0a00", "220100280201ff0a00", "0000fa1201fd"]),
        (26, "Clockwise", ["2c000100c8", "1400ff00000001", "1a00010001", "010000001400ff00000000"]),
        (26, "Anticlockwise", ["2c000100c8", "1600ff00000001", "1a00010001", "010000001600ff00000000"]),
        (27, "Anticlockwise", ["1400ce00000001", "1600ff00000000"]),
    ],
)
def test_templates_move_the_way_chosen(preset_id: int, direction: str, sent: list[str]) -> None:
    model = _at("1.00.14")
    content = layered_template(model, preset_id)
    content["template"]["settings"]["Direction"] = direction

    _, body = next(uploads(frames(model, compile_content(model, content).intent)))

    assert all(bytes.fromhex(part) in body for part in sent)


def test_brilliant_keeps_its_random_range_unfitted() -> None:
    model = _at("1.00.14")
    _, body = next(uploads(frames(model, compile_content(model, layered_template(model, 21)).intent)))

    assert bytes.fromhex("012000021e0a0001ff") in body


@pytest.mark.parametrize("edited_preset", [False, True])
def test_an_effect_built_from_brilliant_is_fitted_to_the_strip(edited_preset: bool) -> None:
    model = _at("1.00.14")
    brilliant = next(preset for preset in model.layered_presets if preset.preset_id == 21)
    built: dict[str, Any] = {"kind": "layered", "layers": [preset_layer_content(layer) for layer in brilliant.layers]}
    if edited_preset:
        built["preset_id"] = 21
        built["layers"][0]["colour_speed"] += 1
    _, body = next(uploads(frames(model, compile_content(model, built, diy_code=37).intent)))

    assert bytes.fromhex("01200002190a0001ff") in body


@pytest.mark.parametrize(
    ("preset_id", "change", "message"),
    [
        (25, {"Background": [[0, 0, 0], [1, 1, 1]]}, "Background needs 1 to 1 colours"),
        (25, {"Speed": 199}, "Speed must be an integer from 200 to 245"),
        (21, {"Colours": [[255, 0, 0]] * 3}, "Colours needs 4 to 8 colours"),
        (21, {"Direction": "Clockwise"}, "settings are Colours, Background, Speed"),
        (27, {"Direction": "Two-way"}, "Direction must be one of Clockwise, Anticlockwise"),
    ],
)
def test_templates_keep_the_app_limits(preset_id: int, change: dict[str, Any], message: str) -> None:
    model = _at("1.00.14")
    content = layered_template(model, preset_id)
    content["template"]["settings"].update(change)

    with pytest.raises(EffectError, match=message):
        compile_content(model, content)


def test_paint_refuses_another_slot() -> None:
    model = _at("1.00.14")
    content = _paint()
    with pytest.raises(EffectError, match="code 800"):
        compile_content(model, content, diy_code=37)


def _paint() -> dict[str, object]:
    segments = [[255, 0, 0]] + [None] * 199
    return {
        "kind": PAINTED_KIND,
        "background": [0, 0, 0],
        "effect": "clockwise",
        "speed": 50,
        "brightness": 100,
        "segments": segments,
    }


_ACTION = (("sensitivity", 50), ("display", "action"))


def _game(game: str, **values: object) -> SetOwn:
    return SetOwn("game", {"game": game, **values})


@pytest.mark.parametrize(
    ("request_", "sent"),
    [
        (_game("sound_wave", sensitivity=60, level=3), ["330514013c00032a0000"]),
        (_game("sound_wave", level=7), ["330514013200077e0000"]),
        (_game("sound_wave", sensitivity=0), ["330514010000021c0000"]),
        (_game("clap", difficulty="high"), ["33051401320100000000"]),
        (_game("clap", display="action", difficulty="medium"), ["33051401320101010000"]),
        (SetOwn("game_round", {"status": "start"}), ["33051402002c01000000"]),
        (SetOwn("game_round", {"status": "stop"}), ["33051402010000000000"]),
    ],
)
def test_games_write_as_the_lamp_expects(request_: SetOwn, sent: list[str]) -> None:
    assert [packet[:10].hex() for packet in frames(_at("1.00.10"), request_)] == sent


def test_games_start_at_firmware_1_00_10() -> None:
    with pytest.raises(ValueError, match="no game setting"):
        frames(_at("1.00.09"), _game("clap"))


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"level": 8}, "between 1 and 7"),
        ({"sensitivity": 100}, "between 0 and 99"),
        ({"display": "flash"}, "unknown"),
        ({"speed": 1}, "unknown"),
    ],
)
def test_games_refuse_settings_out_of_range(value: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        frames(_at("1.00.10"), _game("sound_wave", **value))


@pytest.mark.parametrize(
    ("body", "game"),
    [
        ("3c0003", ("sound_wave", (("sensitivity", 60), ("level", 3)))),
        ("3201000000000000", ("clap", (("sensitivity", 50), ("display", "cycle")))),
        ("3201010230750000", ("clap", (*_ACTION, ("difficulty", "high"), ("remaining_seconds", 270)))),
        ("32010101ffffff", ("clap", (*_ACTION, ("difficulty", "medium"), ("remaining_seconds", 0)))),
        ("32010103ff1000", ("clap", (*_ACTION, ("difficulty", 3), ("remaining_seconds", 0)))),
        ("320205", ("sound_wave", (("sensitivity", 50), ("level", 5)))),
    ],
)
def test_games_read_from_the_mode_reply(body: str, game: tuple[str, tuple[tuple[str, object], ...]]) -> None:
    reply = decode(_at("1.00.10"), frame(0xAA, 0x05, 0x14, bytes.fromhex(body.ljust(16, "0")[:32])))
    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("game", None) and reply.fields["game"] == game


def test_other_modes_leave_the_game_alone() -> None:
    reply = decode(_at("1.00.10"), frame(0xAA, 0x05, 0x04, 0x01, 0x00))
    assert isinstance(reply, Reply) and "game" not in reply.fields


@pytest.mark.parametrize(
    ("body", "result"), [("02983a00", ("won", (("seconds", 15.0),))), ("00", ("lost", ())), ("01", None), ("03", None)]
)
def test_clap_rounds_report_their_result(body: str, result: tuple[str, tuple[tuple[str, float], ...]] | None) -> None:
    reply = decode(_at("1.00.10"), frame(0xEE, 0x35, bytes.fromhex(body)))
    assert isinstance(reply, Reply) and reply.fields["game_result"] == result
