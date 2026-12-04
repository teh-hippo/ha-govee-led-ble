"""Device versions such as "1.06.00", as lamps report firmware and hardware."""

import re

type Version = tuple[int, int, int]  # compares part by part as numbers


def parse(value: object) -> Version | None:
    """Only x.yy.zz parses; anything else is not a version."""
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}\.[0-9]{2}", value) is None:
        return None
    major, minor, patch = (int(part) for part in value.split("."))
    return major, minor, patch
