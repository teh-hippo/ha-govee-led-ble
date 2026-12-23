from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import resolve
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import UNKNOWN_MODE, Reply, decode
from tests.fake_lamp import frame


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
@pytest.mark.parametrize(
    "body",
    [
        (0x04, 100, 1, 0),
        (0x04, 50, 2, 0),
        (0x00, 50, 2, 1, 2, 3),
        (0x4D, 100),
        (0x99, 200),
    ],
)
def test_rhythm_flag_music_readback_ignores_write_limits(sku: str, body: tuple[int, ...]) -> None:
    reply = decode(MODELS[sku], frame(0xAA, 0x05, 0x0F, *body))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", body[0])


@pytest.mark.parametrize("mode", [0x00, 0x0C, 0x0F, 0x47, 0x7E])
def test_a_mode_the_lamp_does_not_have_is_reported_without_details(mode: int) -> None:
    reply = decode(MODELS["H61F5"], frame(0xAA, 0x05, mode, 0x04, 100, 1, 0))

    assert isinstance(reply, Reply) and set(reply.fields) == {"mode"}
    reported = reply.fields["mode"]
    if mode in (0x47, 0x7E):
        assert reported == UNKNOWN_MODE
        return
    assert isinstance(reported, tuple)
    assert reported[0] not in {"static", "scene", "diy", "music"} and reported[1] is None


def test_plain_music_readback_accepts_unknown_mode_and_reported_sensitivity() -> None:
    reply = decode(MODELS["H6127"], frame(0xAA, 0x05, 0x01, 7, 100))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)


def test_early_music_readback_ignores_write_limits_and_unused_flags() -> None:
    reply = decode(MODELS["H6199"], frame(0xAA, 0x05, 0x0C, 5, 100, 2, 2, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 5)


def test_retained_colour_reuse_is_independent_of_music_writer() -> None:
    model = resolve(MODELS["H6102"], "1.00.01", "1.00.00", (1, 1))
    alternate = replace(model, commands=MODELS["H6102"].commands)
    for lamp in (model, alternate):
        intent = intents.complete(intents.MusicIntent("rolling"), {"music_colour": (1, 2, 3)}.get, model=lamp)
        assert intent.colour == (1, 2, 3)


def test_retained_music_readback_keeps_unknown_modes_and_retained_fields() -> None:
    reply = decode(MODELS["H6102"], frame(0xAA, 0x05, 0x01, 7, 50))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)
    assert reply.fields["music_retained"] == 50

    reply = decode(MODELS["H6102"], frame(0xAA, 0x05, 0x01, 1, 9, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["music_retained"] == 9
    assert reply.fields["music_colour"] == (1, 2, 3)


@pytest.mark.parametrize("sku", ["H6138", "H6139", "H613B", "H6159", "H6195"])
def test_styled_music_readback_accepts_out_of_range_fields(sku: str) -> None:
    reply = decode(MODELS[sku], frame(0xAA, 0x05, 0x0E, 1, 100, 1, 10, 11, 12))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 1)


@pytest.mark.parametrize(
    ("sku", "prefix", "flags"),
    [
        ("H6072", "0f 04 32 01 01", {"dynamic": 1, "has_fixed_colour": 1}),
        ("H6199", "0c 05 32 00 01", {"is_calm": 0, "has_fixed_colour": 1}),
        ("H6127", "01 01 32", {}),
    ],
)
def test_music_readback_preserves_known_fields_and_opaque_suffix(sku: str, prefix: str, flags: dict[str, int]) -> None:
    model = MODELS[sku]
    packet = frame(0xAA, 0x05, bytes.fromhex(f"{prefix} 12 34 56 78"))
    notify = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
    music = notify.body.body.mode_body

    assert (music.rgb.red, music.rgb.green, music.rgb.blue) == (18, 52, 86)
    assert {name: getattr(music, name) for name in flags} == flags
    assert music.unknown_tail == packet[2 + len(bytes.fromhex(prefix)) + 3 : -1]
