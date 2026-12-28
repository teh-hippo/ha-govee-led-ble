"""H6102 reports a hardware version only from firmware 1.01.20."""

from ..versions import parse

_FIRST_REPORTED_HARDWARE = "1.01.20"  # firmware from which the hardware version can be trusted
_FIRST_HARDWARE = "1.00.00"


def hardware(firmware: str | None, reported: str | None) -> str | None:
    limit, version = parse(_FIRST_REPORTED_HARDWARE), parse(firmware)
    return _FIRST_HARDWARE if limit is not None and version is not None and version < limit else reported
