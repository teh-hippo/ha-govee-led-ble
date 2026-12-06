"""Uploads that do not join up are refused before anything is sent."""

import pytest

from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import music_body, palette_diy

SCHEMA = "h617a"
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
