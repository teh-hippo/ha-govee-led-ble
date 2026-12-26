"""Music on the original H6199 controller, whose replies share a tag with later ones."""

from typing import Any

from ...protocol.converters import Rgb
from ..music_replies import MusicReading, described
from ..vocab import EARLY_COMMANDS, EarlyMusicCode, MusicMode

ORIGINAL = (
    MusicMode("energetic", EarlyMusicCode.energetic, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", EarlyMusicCode.rhythm, supports_calm=True),
    MusicMode("spectrum", EarlyMusicCode.spectrum),
    MusicMode("rolling", EarlyMusicCode.rolling),
)


def early_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    """Its rhythm style is 1 for dynamic and 0 for calm, the reverse of other lamps with this command."""
    reverse = mode_id == EarlyMusicCode.rhythm
    return EARLY_COMMANDS.music_selector(mode_id, sensitivity, calm=calm != reverse, colour=colour)


def original_reply(data: Any) -> MusicReading:
    return described(data.mode_body.original_music)


def modern_reply(data: Any) -> MusicReading:
    return described(data.mode_body.modern_music)
