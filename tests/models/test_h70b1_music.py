"""Single-curtain microphone uploads, selector edits and recall."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame
from tests.identified import resolve_for


@pytest.mark.parametrize(
    ("name", "code", "tail"),
    [
        ("meteor_shower", 101, "00"),
        ("cross_star", 87, ""),
        ("dream_colour", 102, "ff 00 00 00 00"),
        ("floating_mist", 86, "ff ff"),
        ("spectrum", 84, "ff ff ff 00 01"),
        ("falling_sand", 103, ""),
        ("colour_flip", 127, ""),
        ("christmas_night", 126, "00 00 ff"),
    ],
)
def test_music_entry_and_reported_selector(name, code, tail) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.23", hardware="3.04.01", protocol="2/1")
    sent = frames(model, MusicIntent(name, palette=((1, 2, 3), (4, 5, 6))))
    [(_, envelope)] = uploads(sent)
    assert envelope[2:] == (bytes([0x41, code, 2, 1, 2, 3, 4, 5, 6]) + bytes.fromhex(tail)).ljust(
        len(envelope) - 2, b"\0"
    )
    assert sent[-1] == frame(0x33, 5, 0x13, code, 99)
    reply = decode(model, frame(0xAA, 5, 0x13, code, 255, 1, 1, 2, 3))
    assert isinstance(reply, Reply)
    assert reply.inline_music is not None and reply.inline_music.sensitivity == 99
    assert not reply.inline_music.complete and reply.inline_music.colour is None
    assert intents.resumed(model, reply.fields["mode"], lambda _: None) == MusicIntent(name)


@pytest.mark.parametrize("firmware", [None, "1.00.22"])
def test_below_1_00_23_music_excludes_later_modes(firmware) -> None:
    model = resolve_for(MODELS["H70B1"], firmware=firmware, hardware="3.04.01", protocol="1/1")
    for slug in ("colour_flip", "christmas_night"):
        with pytest.raises(ValueError, match="does not support music mode"):
            frames(model, MusicIntent(slug))


def test_mist_recall_preserves_position_and_sensitivity_edit_skips_upload() -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    edited = MusicIntent("floating_mist", 75, parameters=(("position", "middle_right"),), palette=((1, 2, 3),))
    recall = intents.complete(MusicIntent("floating_mist", 11), lambda _: None, lambda _: edited, model=model)
    sent = frames(model, recall)
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex("41 56 01 01 02 03 13 0d"))
    assert sent[-1] == frame(0x33, 5, 0x13, 86, 11)
    assert frames(model, MusicIntent("floating_mist", 11, sensitivity_only=True)) == [sent[-1]]
