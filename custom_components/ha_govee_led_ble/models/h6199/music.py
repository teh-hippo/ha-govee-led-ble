"""Music on protocol 1/1, whose replies share a tag with other protocols."""

from typing import Any

from ...protocol.converters import Rgb
from ..music_replies import MusicReading, described
from ..vocab import REGISTER_BRIGHTNESS_COMMANDS, Mode0cMusicCode, MusicCode, MusicMode

PROTOCOL_1_1_MUSIC = (
    MusicMode(
        "energetic",
        Mode0cMusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        Mode0cMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "spectrum",
        Mode0cMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spectrum",
    ),
    MusicMode(
        "rolling",
        Mode0cMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Rolling",
    ),
)
STANDARD_MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spectrum",
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Rolling",
    ),
)


def reversed_rhythm_style_selector(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None
) -> bytes:
    """Its rhythm style is 1 for dynamic and 0 for calm, the reverse of other lamps with this command."""
    reverse = mode_id == Mode0cMusicCode.rhythm
    return REGISTER_BRIGHTNESS_COMMANDS.music_selector(mode_id, sensitivity, calm=calm != reverse, colour=colour)


def protocol_1_1_music_reply(data: Any) -> MusicReading:
    return described(data.mode_body.protocol_1_1_music)


def styled_music_reply(data: Any) -> MusicReading:
    return described(data.mode_body.styled_music)
