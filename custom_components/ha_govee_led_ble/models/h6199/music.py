"""Music on protocol 1/1, whose replies share a tag with other protocols."""

from typing import Any

from ...protocol.converters import Rgb
from ...protocol.writers import register_brightness_commands
from .. import music_labels
from ..music_replies import MusicReading, described, keeping_choices
from ..vocab import Mode0cMusicCode, MusicCode, MusicMode

PROTOCOL_1_1_MUSIC = (
    MusicMode(
        "energetic",
        Mode0cMusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        Mode0cMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        Mode0cMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        Mode0cMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
    ),
)
# Every effect starts with style 1, which is calm here.
STANDARD_MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        default_calm=True,
        supports_calm=False,
        label=music_labels.ENERGIC,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        default_calm=True,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        sensitivity_alone=False,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        default_calm=True,
        supports_calm=False,
        label=music_labels.SPECTRUM,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        default_calm=True,
        supports_calm=False,
        label=music_labels.ROLLING,
        sensitivity_alone=False,
    ),
)


def reversed_rhythm_style_selector(
    mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None
) -> bytes:
    """Its rhythm style is 1 for dynamic and 0 for calm, the reverse of other lamps with this command."""
    reverse = mode_id == Mode0cMusicCode.rhythm
    return register_brightness_commands.music_selector(mode_id, sensitivity, calm=calm != reverse, colour=colour)


def protocol_1_1_music_reply(data: Any) -> MusicReading:
    return described(data.mode_body.protocol_1_1_music)


def styled_music_reply(data: Any) -> MusicReading:
    return keeping_choices(described(data.mode_body.styled_music), colour=False)
