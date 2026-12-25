"""Uploads that do not join up are refused before anything is sent."""

import pytest
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble.protocol.converters import Rgb
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard, parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import (
    Transfer,
    early_uploads,
    fragment_byte_indexed,
    fragment_early,
    fragment_word_indexed,
    uploads,
    word_indexed_uploads,
    xor_checksum,
)
from custom_components.ha_govee_led_ble.protocol.writers import counted_palette_music, section_palette
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import (
    early_palette_diy,
    graffiti_scene,
    music_body,
    palette_diy,
    palette_diy_body,
)
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import (
    Cmd,
    music_selector,
    rhythm_flag_music_selector,
)
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.frames import frame
from tests.lamps import EARLY_RECEIVER, HTRANSFER
from tests.lamps import HRGBIC as STRIP

HRGBIC = STRIP.resolve()
HVIDEO = EARLY_RECEIVER.resolve()
SCHEMA = HRGBIC.schema
PIANO_KEYS = 0x34
UPLOAD = palette_diy([(1, 0)], 50, [(255, 0, 0), (0, 0, 255)], combined=False)

_COMPACT = schema_root("compact_music")


def test_section_upload_refuses_missing_secondary_and_excess_sections() -> None:
    section = section_palette.Section(110, 1, 50, ((255, 0, 0),))
    with pytest.raises(ValueError, match="secondary palette"):
        section_palette.upload((section,), paired=True)
    with pytest.raises(ValueError, match="number of section"):
        section_palette.upload((section, section), paired=False)


@pytest.mark.parametrize(
    "body",
    [bytes.fromhex("01000000000000000100000000"), bytes.fromhex("01020001020304050202aabbccddee031122334455668899")],
)
def test_graffiti_upload_strips_only_its_parsed_header(body: bytes) -> None:
    sent = graffiti_scene(body)
    assert guard(SCHEMA, sent) == sent
    [(end, envelope)] = uploads(sent)
    assert end == len(sent) - 1
    assert envelope[2 : 3 + len(body) - 2] == b"\x07" + body[2:]
    assert reply_keys(HRGBIC, sent) == [None] * (len(sent) - 1) + [("ack", 0xA3, 0x07)]
    assert decode(HRGBIC, frame(0xA3, 0x07, 0, 1)) == Ack(("ack", 0xA3, 0x07), True)
    assert decode(HRGBIC, frame(0xA3, 0x07, 1, 0)) == Ack(("ack", 0xA3, 0x07), False)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        bytes.fromhex("020000000000000000"),
        bytes.fromhex("0100000000000000"),
        bytes.fromhex("01000000000000000200"),
    ],
)
def test_graffiti_refuses_invalid_reference_header_or_record_walk(body: bytes) -> None:
    with pytest.raises((EOFError, KaitaiStructError, ValueError)):
        graffiti_scene(body)


def test_graffiti_accepts_reference_final_record_overrun() -> None:
    body = bytes.fromhex("010000000000000001ff")
    sent = graffiti_scene(body)
    [(end, envelope)] = uploads(sent)
    assert end == len(sent) - 1
    assert envelope[2:11] == b"\x07" + body[2:]


def test_graffiti_upload_is_not_granted_by_the_shared_block() -> None:
    sent = graffiti_scene(bytes.fromhex("01000000000000000100000000"))
    with pytest.raises(RefusedFrameError):
        guard(HVIDEO.schema, sent)


@pytest.mark.parametrize(
    ("mode", "settings", "tail"),
    [
        (0x39, {"style": 1}, b"\x01\x00"),
        (0x38, {"style": 0}, b"\x00\x00"),
        (0x54, {"gradient": 1}, b"\x01\x00"),
        (0x55, {"gradient": 0}, b"\x00\x00"),
        (0x63, {"gradient": 1, "direction": 0}, b"\x01\x00\x00"),
        (0x64, {"gradient": 0, "direction": 1}, b"\x00\x01\x00"),
        (0x33, {"gradient": 1, "companion": 25}, b"\x01\x19"),
        (0x65, {"direction": 1}, b"\x01"),
    ],
)
def test_compact_music_uses_mode_specific_tails(mode: int, settings: dict[str, int], tail: bytes) -> None:
    sent = counted_palette_music.music_body(_COMPACT.ModeCode(mode), [(1, 2, 3)], settings)
    [(_, envelope)] = uploads(sent)
    assert envelope[2 : 8 + len(tail)] == bytes((0x41, mode, 1, 1, 2, 3)) + tail
    decoded = parse(_COMPACT, envelope[3:])
    assert decoded.mode == mode


def test_compact_music_refuses_unknown_modes_and_text_parameters() -> None:
    with pytest.raises(ValueError, match="no music layout"):
        counted_palette_music.music_body(0xFF, [], {})
    with pytest.raises(ValueError, match="companion must be an integer"):
        counted_palette_music.music_body(_COMPACT.ModeCode.hopping, [(1, 2, 3)], {"gradient": 1, "companion": "25"})


def test_compact_music_does_not_replace_the_standard_hopping_layout() -> None:
    standard = music_body(
        0x33,
        [(1, 2, 3)],
        {
            "background": (0, 0, 0),
            "rel_brightness": 25,
            "speed": 98,
            "piece_length_min": 1,
            "piece_length_max": 3,
            "piece_count_min": 1,
            "piece_count_max": 6,
        },
    )
    compact = counted_palette_music.music_body(_COMPACT.ModeCode.hopping, [(1, 2, 3)], {"gradient": 1, "companion": 25})
    assert b"".join(standard) != b"".join(compact)
    assert guard(SCHEMA, standard) == standard
    with pytest.raises(ValueError, match="requires"):
        counted_palette_music.music_body(_COMPACT.ModeCode.hopping, [(1, 2, 3)], {"gradient": 1})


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
        pytest.param([_with(_with(UPLOAD[0], 1, 255), 3, 1)], "index", id="trailer-without-start"),
        pytest.param([_with(UPLOAD[0], 1, 5), *UPLOAD[1:]], "index", id="out-of-order"),
        pytest.param([_with(UPLOAD[0], 3, len(UPLOAD) + 1), *UPLOAD[1:]], "envelope", id="wrong-frame-count"),
        pytest.param([_with(UPLOAD[0], 2, 0x02), *UPLOAD[1:]], "validation failed", id="bad-marker"),
    ],
)
def test_a_broken_upload_is_refused(frames: list[bytes], reason: str) -> None:
    with pytest.raises(RefusedFrameError, match=reason):
        guard(SCHEMA, frames)


@pytest.mark.parametrize(
    ("model", "upload"),
    [
        (HVIDEO, early_palette_diy([(1, 0)], 50, [(255, 0, 0)], combined=False)),
        (HRGBIC, UPLOAD),
        (HTRANSFER.resolve(), fragment_word_indexed(0x58, bytes(45))),
    ],
)
def test_command_before_upload_trailer_is_refused(model, upload) -> None:
    with pytest.raises(ValueError, match="interrupted"):
        reply_keys(model, [upload[0], frame(0x33, 1, 1), *upload[1:]])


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
    with pytest.raises(ValueError, match="music parameters"):
        music_body(PIANO_KEYS, [(255, 0, 0)], settings)


@pytest.mark.parametrize(
    ("transfers", "taken"),
    [
        pytest.param(frozenset({Transfer.BYTE_INDEX, Transfer.EARLY}), True, id="a-route-takes-a1"),
        pytest.param(frozenset({Transfer.BYTE_INDEX}), False, id="no-route-takes-a1"),
    ],
)
def test_an_upload_travels_only_in_a_transfer_a_route_declares(transfers, taken: bool) -> None:
    upload = early_palette_diy([(1, 0)], 50, [(255, 0, 0)], combined=False)
    if taken:
        assert guard(HVIDEO.schema, upload, transfers) == upload
    else:
        with pytest.raises(RefusedFrameError, match="no A1 uploads"):
            guard(HVIDEO.schema, upload, transfers)


@pytest.mark.parametrize("size", [0, 1, 12, 13, 28, 29, 44, 4096])
def test_word_indexed_upload_round_trip_has_no_padding_and_a_short_terminator(size: int) -> None:
    body = bytes(i % 256 for i in range(size))
    sent = fragment_word_indexed(0x58, body)
    assert guard("htransfer", sent, frozenset({Transfer.WORD_INDEX})) == sent
    [(end, envelope)] = word_indexed_uploads(sent)
    assert end == len(sent) - 1
    assert envelope[4:] == body
    assert sent[-1][1:3] == b"\xff\xff"
    assert len(sent[-1]) == (4 if size <= 12 else (size - 12 - 1) % 16 + 5)


def test_word_indexed_upload_acknowledges_only_the_end_and_uses_the_subtype() -> None:
    model = HTRANSFER.resolve()
    sent = fragment_word_indexed(0x58, bytes(45))
    key = ("ack", 0xA4, 0x58)
    assert reply_keys(model, sent) == [None] * (len(sent) - 1) + [key]
    assert decode(model, frame(0xA4, 0x58, 0)) == Ack(key, True)
    assert decode(model, frame(0xA4, 0x58, 1)) == Ack(key, False)


def test_broken_word_indexed_uploads_are_refused() -> None:
    sent = fragment_word_indexed(0x58, bytes(45))
    for broken in (sent[:-1], sent[1:], [sent[0], sent[2], sent[1], sent[3]], [_with(sent[0], 4, 9), *sent[1:]]):
        with pytest.raises(RefusedFrameError):
            guard("htransfer", broken, frozenset({Transfer.WORD_INDEX}))
    with pytest.raises(RefusedFrameError):
        guard("htransfer", sent)


def test_early_upload_requires_ordered_data_between_header_and_trailer() -> None:
    sent = fragment_early(bytes(32))
    for broken in (sent[1:], sent[:-1], [sent[0], sent[-1]], [sent[0], *sent[2:]]):
        with pytest.raises(ValueError, match=r"index|no final frame|data frames"):
            list(early_uploads(broken))


def test_word_indexed_upload_requires_a_header_and_full_continuations() -> None:
    sent = fragment_word_indexed(0x58, bytes(45))
    with pytest.raises(ValueError, match="no start frame"):
        list(word_indexed_uploads(sent[-1:]))
    short = sent[1][:-2]
    with pytest.raises(ValueError, match="continuation frame is short"):
        list(word_indexed_uploads([sent[0], short + bytes([xor_checksum(short)]), *sent[2:]]))


def test_a_combined_palette_diy_travels_in_early_frames() -> None:
    upload = early_palette_diy([(1, 0), (2, 1)], 50, [(255, 0, 0)], combined=True)
    assert guard(HVIDEO.schema, upload, frozenset({Transfer.EARLY})) == upload


def test_early_upload_requires_the_matching_full_ack_after_the_trailer() -> None:
    upload = early_palette_diy([(1, 0)], 50, [(255, 0, 0)], combined=False)
    key = ("ack", 0xA1, 0x02)
    accepted = frame(0xA1, 0x02, 0, 0xFE)
    assert reply_keys(HVIDEO, upload) == [None] * (len(upload) - 1) + [key]
    assert decode(HVIDEO, accepted) == Ack(key, True)
    assert decode(HVIDEO, frame(0xA1, 0x02, 1)) == Ack(key, False)
    assert decode(HVIDEO, frame(0xA1, 0x03, 0)) == Ack(("ack", 0xA1, 0x03), True)
    assert decode(HVIDEO, accepted[:3]) is None
    assert decode(HVIDEO, accepted[:-1] + b"\0") is None


def test_rhythm_flag_music_selector_encodes_inline_rhythm_and_companion_modes() -> None:
    rhythm = parse(Cmd, rhythm_flag_music_selector(0x04, 99, calm=False)).body.sub_body
    assert (int(rhythm.mode_id), rhythm.sensitivity, rhythm.dynamic, rhythm.has_fixed_colour) == (0x04, 99, 1, 0)
    rhythm_calm = parse(Cmd, rhythm_flag_music_selector(0x04, 50, calm=True, colour=(1, 2, 3))).body.sub_body
    assert (rhythm_calm.dynamic, rhythm_calm.has_fixed_colour) == (0, 1)
    assert (rhythm_calm.rgb.red, rhythm_calm.rgb.green, rhythm_calm.rgb.blue) == (1, 2, 3)
    energetic = parse(Cmd, rhythm_flag_music_selector(0x00, 99, colour=(4, 5, 6))).body.sub_body
    assert (int(energetic.mode_id), energetic.has_fixed_colour) == (0x00, 1)
    assert (energetic.rgb.red, energetic.rgb.green, energetic.rgb.blue) == (4, 5, 6)
    companion = parse(Cmd, rhythm_flag_music_selector(0x50, 99)).body.sub_body
    assert (int(companion.mode_id), companion.sensitivity, companion.has_inline_colour) == (0x50, 99, False)
    decoded = decode(HRGBIC, frame(0xAA, 0x05, 0x0F, 0x50, 99))
    assert isinstance(decoded, Reply) and decoded.fields == {"mode": ("music", 0x50)}


@pytest.mark.parametrize(
    ("mode", "colour", "expected"),
    [
        (0x00, None, "3305130063000000000000000000000000000046"),
        (0x01, (255, 0, 0), "33051301630001ff0000000000000000000000b9"),
    ],
)
def test_music_selector_carries_dynamic_and_soft_styles_inline(mode: int, colour: Rgb | None, expected: str) -> None:
    assert music_selector(mode, 99, colour=colour).hex() == expected
    decoded = decode(HRGBIC, frame(0xAA, bytes.fromhex(expected)[1:-1]))
    assert isinstance(decoded, Reply) and decoded.fields["mode"] == ("music", mode)


def test_palette_only_music_body_writes_empty_tail() -> None:
    frames = music_body(0x50, [(255, 0, 0), (0, 255, 0)], {})
    assert guard(SCHEMA, frames) == frames
    assert frames[0][4:13] == bytes([0x41, 0x50, 0x02, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x00])


@pytest.mark.parametrize("code", [0x49, 0x50, 0x51, 0x52])
@pytest.mark.parametrize("count", range(1, 9))
def test_palette_music_preserves_the_unedited_zero_suffix(code: int, count: int) -> None:
    palette = [(1, 2, 3)] * count
    expected_body = bytes([code, count, *([1, 2, 3] * count), 0])
    assert music_body(code, palette, {}) == fragment_byte_indexed(0x41, expected_body)


@pytest.mark.parametrize("code", [0x51, 0x84, 0x85, 0x92, 0xA3])
def test_palette_only_music_selectors_round_trip(code: int) -> None:
    uploaded = music_body(code, [(255, 0, 0)], {})
    assert guard(SCHEMA, uploaded) == uploaded
    assert uploaded[0][4:10] == bytes([0x41, code, 1, 255, 0, 0])
    command = music_selector(code, 99)
    assert guard(SCHEMA, [command]) == [command]
    decoded = decode(HRGBIC, frame(0xAA, 0x05, 0x13, code, 99))
    assert isinstance(decoded, Reply) and decoded.fields == {"mode": ("music", code)}


@pytest.mark.parametrize("code", [0x07, 0x34])
def test_piano_selectors_share_a_tail_without_changing_the_wire_selector(code: int) -> None:
    settings = {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 5, "off_maximum": 7}
    uploaded = music_body(code, [(255, 0, 0)], settings)
    assert guard(SCHEMA, uploaded) == uploaded
    assert uploaded[0][4:15] == bytes([0x41, code, 1, 255, 0, 0, 0, 15, 10, 5, 7])
    assert guard(SCHEMA, [music_selector(code, 99)])


@pytest.mark.parametrize(("code", "settings", "tail"), [(0x7C, {"start_point": "out"}, b"\x01"), (0x7D, {}, b"")])
def test_new_music_modes_use_their_observed_tails(code: int, settings: dict[str, int | str], tail: bytes) -> None:
    frames = music_body(code, [(255, 0, 0)], settings)
    assert guard(SCHEMA, frames) == frames
    assert frames[0][4 : 10 + len(tail)] == bytes([0x41, code, 0x01, 0xFF, 0x00, 0x00]) + tail


def test_strike_palette_diy_uses_its_body_without_a_variant_byte() -> None:
    body = palette_diy_body(
        [(0x8C, 0)],
        50,
        [(255, 0, 0)],
        combined=False,
        layout="strike",
        tail=(20, 80),
    )
    assert body == bytes.fromhex("8c3203ff00001450")
    frames = palette_diy(
        [(0x8C, 0)],
        50,
        [(255, 0, 0)],
        combined=False,
        layout="strike",
        tail=(20, 80),
    )
    assert guard(SCHEMA, frames) == frames

    invalid = [_with(frames[0], 11, 0)]
    with pytest.raises(RefusedFrameError):
        guard(SCHEMA, invalid)

    missing_tail = fragment_byte_indexed(0x04, bytes.fromhex("8c3203ff0000"))
    with pytest.raises(RefusedFrameError):
        guard(SCHEMA, missing_tail)


def test_sprawl_rejects_an_undefined_start_point_on_the_wire() -> None:
    frames = music_body(0x7C, [(255, 0, 0)], {"start_point": "out"})
    broken = [_with(frames[0], 10, 3)]

    with pytest.raises(RefusedFrameError):
        guard(SCHEMA, broken)
