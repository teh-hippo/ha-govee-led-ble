"""Built-in microphone effects: their uploads, settings and firmware."""

import pytest

from custom_components.ha_govee_led_ble.models.music import bind_music
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame
from tests.identified import resolve_for

_LATER = "1.00.25"
_PALETTE = ((1, 2, 3), (4, 5, 6), (7, 8, 9))


def _model(firmware: str | None):
    return resolve_for(MODELS["H6020"], firmware=firmware, protocol="1/1")


@pytest.mark.parametrize(
    ("firmware", "name", "code", "tail"),
    [
        (_LATER, "energetic", 57, ""),
        (_LATER, "fire", 64, ""),
        (_LATER, "separation", 65, "00 01 00 63"),
        (_LATER, "hopping", 66, "00 00 ff 14"),
        (_LATER, "bloom", 67, "ff eb 24 14"),
        (_LATER, "gridding", 68, "00 00 ff 14"),
        (_LATER, "ripple", 69, "00 00 ff 14"),
        (_LATER, "kaleidoscope", 70, ""),
        (_LATER, "meteor_shower", 71, "00 00 ff 14"),
        (_LATER, "flexing", 72, ""),
        (_LATER, "sky", 73, "00 00 ff"),
        (_LATER, "color_painting", 74, "00 00 00 ff 14"),
        (_LATER, "dandelion", 75, "00 01 00 00 ff 14"),
        (_LATER, "drifting", 76, "00 00 ff 14"),
        (_LATER, "windmill", 77, "00"),
        (_LATER, "beat_a", 78, "00"),
        (_LATER, "beat_b", 79, "01"),
        ("1.00.24", "rhythm", 56, "01"),
        ("1.00.24", "dandelion", 75, "00 01"),
    ],
)
def test_music_upload_and_reported_selector(firmware: str, name: str, code: int, tail: str) -> None:
    model = _model(firmware)
    sent = frames(model, MusicIntent(name, palette=_PALETTE))
    [(_, envelope)] = uploads(sent)
    body = bytes([0x41, code, len(_PALETTE), *sum(_PALETTE, ())]) + bytes.fromhex(tail)
    assert envelope[2:] == body.ljust(len(envelope) - 2, b"\0")
    assert sent[-1] == frame(0x33, 5, 0x13, code, 99)
    reply = decode(model, frame(0xAA, 5, 0x13, code, 99))
    assert isinstance(reply, Reply)
    assert intents.resumed(model, reply.fields["mode"], lambda _: None) == MusicIntent(name)


@pytest.mark.parametrize(
    ("name", "parameters", "tail"),
    [
        ("separation", (("gradient", True), ("direction", "spread")), "01 03 00 63"),
        ("hopping", (("base_colour", (9, 8, 7)), ("relative_brightness", 5)), "09 08 07 05"),
        ("sky", (("base_colour", (9, 8, 7)),), "09 08 07"),
        (
            "dandelion",
            (("direction", "down"), ("colourful_effect", False), ("relative_brightness", 30)),
            "0100 0000ff1e",
        ),
        ("windmill", (("direction", "counterclockwise"),), "01"),
    ],
)
def test_music_settings_reach_the_upload(name: str, parameters: tuple[tuple[str, object], ...], tail: str) -> None:
    sent = frames(_model(_LATER), MusicIntent(name, palette=_PALETTE, parameters=parameters))
    [(_, envelope)] = uploads(sent)
    assert envelope[4:].startswith(bytes([len(_PALETTE), *sum(_PALETTE, ())]) + bytes.fromhex(tail))


@pytest.mark.parametrize("firmware", [None, "1.00.24"])
def test_below_1_00_25_excludes_later_effects(firmware: str | None) -> None:
    for name in ("beat_a", "beat_b"):
        with pytest.raises(ValueError, match="does not support music mode"):
            frames(_model(firmware), MusicIntent(name))
    with pytest.raises(ValueError, match="does not support music mode"):
        frames(_model(_LATER), MusicIntent("rhythm"))


@pytest.mark.parametrize(
    ("name", "minimum"),
    [
        ("separation", 2),
        ("gridding", 2),
        ("kaleidoscope", 2),
        ("flexing", 2),
        ("dandelion", 2),
        ("drifting", 3),
        ("windmill", 3),
    ],
)
def test_music_palette_minimum(name: str, minimum: int) -> None:
    with pytest.raises(ValueError, match=f"{minimum} to 8 colours"):
        frames(_model(_LATER), MusicIntent(name, palette=((1, 2, 3),) * (minimum - 1)))


def test_sky_starts_green_over_blue() -> None:
    [(_, envelope)] = uploads(frames(_model(_LATER), MusicIntent("sky")))
    assert envelope[2:].startswith(bytes.fromhex("41 49 01 00ff00 0000ff"))


@pytest.mark.parametrize(
    ("firmware", "rhythm", "last"),
    [("1.00.24", "rhythm", ["dandelion"]), ("1.00.25", "beat_a", ["dandelion", "beat_b"])],
)
def test_h6020_music_order(firmware: str, rhythm: str, last: list[str]) -> None:
    music = bind_music(_model(firmware), lights=250)
    assert music is not None

    assert [mode.slug for mode in music.modes] == [
        "ripple",
        "separation",
        "flexing",
        "kaleidoscope",
        "energetic",
        rhythm,
        "gridding",
        "windmill",
        "fire",
        "sky",
        "color_painting",
        "bloom",
        "meteor_shower",
        "hopping",
        "drifting",
        *last,
    ]


def test_music_reports_its_sensitivity() -> None:
    decoded = decode(_model(_LATER), frame(0xAA, 5, 0x13, 57, 42))
    assert isinstance(decoded, Reply) and (observed := decoded.inline_music)
    assert (observed.sensitivity, observed.colour) == (42, None)
