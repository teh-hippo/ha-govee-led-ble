"""The board the lamp reports through its hardware version."""

from ..versions import ReportedVersion


def bk_01(hw: ReportedVersion) -> bool:
    """BK boards report seven characters such as "2.01.00"."""
    return hw.seven_characters_with_major("2") and hw.text is not None and hw.text.split(".")[1] == "01"
