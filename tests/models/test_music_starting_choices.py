"""The style and colour a music effect starts with, as the reference has them."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame
from tests.identified import resolve_for


def test_h6199_starts_every_effect_in_style_one_until_the_lamp_reports_another() -> None:
    model = resolve_for(MODELS["H6199"], protocol="2/1")
    for mode, code in (("energetic", 5), ("rhythm", 3), ("spectrum", 4), ("rolling", 6)):
        assert frames(model, MusicIntent(mode))[-1][:7] == bytes((0x33, 0x05, 0x13, code, 99, 1, 0))
    assert frames(model, MusicIntent("spectrum", kept_calm=False))[-1][5] == 0


@pytest.mark.parametrize(
    ("sku", "start", "kept"),
    [
        ("H605C", "33 05 13 04 63 00 00 ff 00 00", "33 05 13 04 63 01 00 11 22 33"),
        ("H8604", "33 05 13 04 63 00 00 00 ff 00 00", "33 05 13 04 63 01 00 00 11 22 33"),
    ],
)
def test_automatic_music_carries_the_kept_style_and_colour(sku: str, start: str, kept: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    for intent, expected in (
        (MusicIntent("spectrum"), start),
        (MusicIntent("spectrum", kept_calm=True, kept_colour=(17, 34, 51)), kept),
    ):
        sent = bytes.fromhex(expected)
        assert frames(model, intent)[-1][: len(sent)] == sent


def test_a_calm_rhythm_reply_is_kept_for_the_next_effect() -> None:
    model = resolve_for(MODELS["H605C"], protocol="1/1")
    reply = decode(model, frame(0xAA, 0x05, 0x13, 0x03, 0x63, 0x01, 0x01, 0x11, 0x22, 0x33))
    assert isinstance(reply, Reply)
    assert reply.fields["music_calm"] is True
    assert reply.fields["music_colour_kept"] == (17, 34, 51)
