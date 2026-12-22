"""Music selection on the original H6199 controller."""

from ...protocol.converters import Rgb
from ..vocab import EARLY_COMMANDS, EarlyMusicCode


def early_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    """Its rhythm style is 1 for dynamic and 0 for calm, the reverse of other lamps with this command."""
    reverse = mode_id == EarlyMusicCode.rhythm
    return EARLY_COMMANDS.music_selector(mode_id, sensitivity, calm=calm != reverse, colour=colour)
