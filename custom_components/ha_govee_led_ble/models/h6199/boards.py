"""The board the lamp reports through its hardware version."""

from ..versions import ReportedVersion


def frk_v1(hw: ReportedVersion) -> bool:
    """FRK boards report seven characters such as "3.01.00"; "3.04.xx" is a different board."""
    return hw.seven_characters_with_major("3") and hw.text is not None and hw.text.split(".")[1] != "04"
