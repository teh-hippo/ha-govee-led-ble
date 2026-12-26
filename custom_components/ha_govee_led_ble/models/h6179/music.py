"""Music replies of the original controller."""

from dataclasses import replace
from typing import Any

from ..music_replies import MusicReading, styled_music

_SENSITIVITY_MAX = 99


def capped_styled_music(data: Any) -> MusicReading:
    """It can report more sensitivity than it accepts."""
    reading = styled_music(data)
    if (detail := reading.detail) is None:
        return reading
    return replace(reading, detail=replace(detail, sensitivity=min(detail.sensitivity, _SENSITIVITY_MAX)))
