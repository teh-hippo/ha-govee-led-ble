"""Uploads that do not join up are refused before anything is sent."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse
from custom_components.ha_govee_led_ble.protocol.transport import Transfer, a4_uploads, fragment_a4, xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import music_body, palette_diy, palette_diy_a1
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd, music_selector_0f
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.fake_lamp import frame
from tests.lamps import HRGBIC, HVIDEO, PARTS

SCHEMA = HRGBIC.schema
PIANO_KEYS = 0x34
UPLOAD = palette_diy([(1, 0)], 50, [(255, 0, 0), (0, 0, 255)], combined=False)


def _with(frame: bytes, position: int, value: int) -> bytes:
    """The frame with one byte changed and its checksum fixed, so only the joining is wrong."""
    body = bytearray(frame[:-1])
    body[position] = value
    return bytes(body) + bytes([xor_checksum(body)])


def test_a_whole_upload_passes() -> None:
    assert guard(SCHEMA, UPLOAD) == UPLOAD


@pytest.mark.parametrize(
    ("frames", "reason"),
    [
        pytest.param(UPLOAD[:-1], "no final frame", id="missing-final-frame"),
        pytest.param([_with(UPLOAD[0], 1, 5), *UPLOAD[1:]], "index", id="out-of-order"),
        pytest.param([_with(UPLOAD[0], 3, len(UPLOAD) + 1), *UPLOAD[1:]], "envelope", id="wrong-frame-count"),
        pytest.param([_with(UPLOAD[0], 2, 0x02), *UPLOAD[1:]], "validation failed", id="bad-marker"),
    ],
)
def test_a_broken_upload_is_refused(frames: list[bytes], reason: str) -> None:
    with pytest.raises(RefusedFrameError, match=reason):
        guard(SCHEMA, frames)


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param({"gradient": 0, "keys": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7}, id="misnamed"),
        pytest.param(
            {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7, "fade": 0}, id="extra"
        ),
    ],
)
def test_music_settings_must_be_the_modes_own(settings: dict[str, int]) -> None:
    with pytest.raises(Exception):  # noqa: B017, PT011  # the schema refuses the tail whichever way it is wrong
        music_body(PIANO_KEYS, [(255, 0, 0)], settings)


@pytest.mark.parametrize(
    ("transfers", "taken"),
    [
        pytest.param(frozenset({Transfer.A3, Transfer.A1}), True, id="a-route-takes-a1"),
        pytest.param(frozenset({Transfer.A3}), False, id="no-route-takes-a1"),
    ],
)
def test_an_upload_travels_only_in_a_transfer_a_route_declares(transfers, taken: bool) -> None:
    upload = palette_diy_a1([(1, 0)], 50, [(255, 0, 0)], combined=False)
    if taken:
        assert guard(HVIDEO.schema, upload, transfers) == upload
    else:
        with pytest.raises(RefusedFrameError, match="no A1 uploads"):
            guard(HVIDEO.schema, upload, transfers)


@pytest.mark.parametrize("size", [0, 1, 12, 13, 28, 29, 44, 4096])
def test_a4_round_trip_has_no_padding_and_a_short_terminator(size: int) -> None:
    body = bytes(i % 256 for i in range(size))
    sent = fragment_a4(0x58, body)
    assert guard("htransfer", sent, frozenset({Transfer.A4})) == sent
    [(end, envelope)] = a4_uploads(sent)
    assert end == len(sent) - 1
    assert envelope[4:] == body
    assert sent[-1][1:3] == b"\xff\xff"
    assert len(sent[-1]) == (4 if size <= 12 else (size - 12 - 1) % 16 + 5)


def test_a4_acknowledges_only_the_end_and_uses_the_subtype() -> None:
    model = replace(PARTS, sku="HTRANSFER")
    sent = fragment_a4(0x58, bytes(45))
    key = ("ack", 0xA4, 0x58)
    assert reply_keys(model, sent) == [None] * (len(sent) - 1) + [key]
    assert decode(model, frame(0xA4, 0x58, 0)) == Ack(key, True)
    assert decode(model, frame(0xA4, 0x58, 1)) == Ack(key, False)


def test_broken_a4_uploads_are_refused() -> None:
    sent = fragment_a4(0x58, bytes(45))
    for broken in (sent[:-1], sent[1:], [sent[0], sent[2], sent[1], sent[3]], [_with(sent[0], 4, 9), *sent[1:]]):
        with pytest.raises(RefusedFrameError):
            guard("htransfer", broken, frozenset({Transfer.A4}))
    with pytest.raises(RefusedFrameError):
        guard("htransfer", sent)


def test_a_combined_palette_diy_travels_in_a1_frames() -> None:
    upload = palette_diy_a1([(1, 0), (2, 1)], 50, [(255, 0, 0)], combined=True)
    assert guard(HVIDEO.schema, upload, frozenset({Transfer.A1})) == upload


def test_music_selector_0f_encodes_inline_rhythm_and_companion_modes() -> None:
    rhythm = parse(Cmd, music_selector_0f(0x04, 99, calm=False)).body.sub_body
    assert (int(rhythm.mode_id), rhythm.sensitivity, rhythm.dynamic, rhythm.has_fixed_colour) == (0x04, 99, 1, 0)
    rhythm_calm = parse(Cmd, music_selector_0f(0x04, 50, calm=True, colour=(1, 2, 3))).body.sub_body
    assert (rhythm_calm.dynamic, rhythm_calm.has_fixed_colour) == (0, 1)
    assert (rhythm_calm.rgb.red, rhythm_calm.rgb.green, rhythm_calm.rgb.blue) == (1, 2, 3)
    energetic = parse(Cmd, music_selector_0f(0x00, 99, colour=(4, 5, 6))).body.sub_body
    assert (int(energetic.mode_id), energetic.has_fixed_colour) == (0x00, 1)
    assert (energetic.rgb.red, energetic.rgb.green, energetic.rgb.blue) == (4, 5, 6)
    companion = parse(Cmd, music_selector_0f(0x50, 99)).body.sub_body
    assert (int(companion.mode_id), companion.sensitivity, companion.has_inline_colour) == (0x50, 99, False)
    decoded = decode(HRGBIC, frame(0xAA, 0x05, 0x0F, 0x50, 99))
    assert isinstance(decoded, Reply) and decoded.fields == {"mode": ("music", 0x50)}


def test_palette_only_music_body_writes_empty_tail() -> None:
    frames = music_body(0x50, [(255, 0, 0), (0, 255, 0)], {})
    assert guard(SCHEMA, frames) == frames
    assert frames[0][4:13] == bytes([0x41, 0x50, 0x02, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x00])
