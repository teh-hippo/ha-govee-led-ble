"""Dotted-decimal firmware version parsing and comparison."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Self


@dataclass(frozen=True, order=True, slots=True)
class FirmwareVersion:
    """A numerically comparable major.xx.xx version, as devices report firmware and hardware."""

    _components: tuple[int, ...]

    @classmethod
    def parse(cls, value: object) -> Self | None:
        if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}\.[0-9]{2}", value) is None:
            return None
        components = [int(component) for component in value.split(".")]
        while len(components) > 1 and components[-1] == 0:
            components.pop()  # 1.06.00 compares equal to 1.06
        return cls(tuple(components))
