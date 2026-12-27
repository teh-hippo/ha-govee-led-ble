"""Device versions such as "1.06.00", as lamps report firmware and hardware."""

import re
from dataclasses import dataclass, field

type Version = int  # the reported text without its dots, read as one number: "1.0.25" is 1025 and "1.00.25" is 10025

_NUMBER = re.compile(r"[+-]?\d+")
_INT32 = range(-(2**31), 2**31)
_FULL_LENGTH = len("1.00.00")
_PARTS = 3


def parse(value: object) -> Version | None:
    """Drop every dot and read the rest as one signed 32-bit number; reported text that is not one reads as 0."""
    if not isinstance(value, str):
        return None
    if _NUMBER.fullmatch(digits := value.replace(".", "")) is None:
        return 0
    number = int(digits)
    return number if number in _INT32 else 0


def _split(text: str) -> list[str]:
    """Split on dots, dropping trailing empty parts."""
    parts = text.split(".")
    while parts and not parts[-1]:
        parts.pop()
    return parts


@dataclass(frozen=True, slots=True)
class ReportedVersion:
    """An absent version satisfies no version predicate; a malformed one compares as 0."""

    text: str | None
    boundaries: set[str | None] | None = field(default=None, compare=False, repr=False)

    @property
    def value(self) -> Version | None:
        return parse(self.text)

    def _bound(self, text: str) -> Version:
        bound = parse(text)
        if bound is None:
            raise ValueError(f"Invalid version boundary: {text}")
        if self.boundaries is not None:
            self.boundaries.add(text)
        return bound

    def at_least(self, minimum: str) -> bool:
        bound = self._bound(minimum)
        return (value := self.value) is not None and value >= bound

    def below(self, maximum: str) -> bool:
        bound = self._bound(maximum)
        return (value := self.value) is not None and value < bound

    def in_half_open_range(self, minimum: str, maximum: str) -> bool:
        return self.at_least(minimum) and self.below(maximum)

    def one_of(self, *versions: str) -> bool:
        choices = tuple(map(self._bound, versions))
        if self.boundaries is not None:
            self.boundaries.update(str(choice + 1) for choice in choices)
        return self.value in choices

    def seven_characters_with_major(self, major: str) -> bool:
        """Seven characters in three dot-separated parts, the first being ``major``; "1.0.25" is not 1.x."""
        if self.boundaries is not None:
            self.boundaries.add(f"{major}.00.00")
        if self.value is None or self.text is None or len(self.text) != _FULL_LENGTH:
            return False
        parts = _split(self.text)
        return len(parts) == _PARTS and parts[0] == major
