"""Music on protocol 1/1, whose replies share a tag with other protocols."""

from typing import Any

from ...protocol.converters import Rgb
from ..music_replies import MusicReading, described
from ..vocab import EARLY_COMMANDS, EarlyMusicCode, MusicCode, MusicMode

PROTOCOL_1_1_MUSIC = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None, supports_calm=False),
    MusicMode(
        "rhythm",
        EarlyMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
    ),
    MusicMode(
        "spectrum",
        EarlyMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
    MusicMode(
        "rolling",
        EarlyMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
)
STANDARD_MUSIC = (
    MusicMode("energetic", MusicCode.energetic, colour_modes=(), default_colour_mode=None, supports_calm=False),
    MusicMode(
        "rhythm", MusicCode.rhythm, supports_calm=True, colour_modes=("auto", "specified"), default_colour_mode="auto"
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
    ),
)


def reversed_rhythm_style_selector(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None
) -> bytes:
    """Its rhythm style is 1 for dynamic and 0 for calm, the reverse of other lamps with this command."""
    reverse = mode_id == EarlyMusicCode.rhythm
    return EARLY_COMMANDS.music_selector(mode_id, sensitivity, calm=calm != reverse, colour=colour)


def protocol_1_1_music_reply(data: Any) -> MusicReading:
    return described(data.mode_body.protocol_1_1_music)


def styled_music_reply(data: Any) -> MusicReading:
    return described(data.mode_body.styled_music)
