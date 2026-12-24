"""Device versions such as "1.06.00", as lamps report firmware and hardware."""

import re
from dataclasses import dataclass, field

type Version = tuple[int, int, int]  # compares part by part as numbers


def parse(value: object) -> Version | None:
    """Only x.yy.zz parses; anything else is not a version."""
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,3}\.[0-9]{2}\.[0-9]{2}", value) is None:
        return None
    major, minor, patch = (int(part) for part in value.split("."))
    return major, minor, patch


@dataclass(frozen=True, slots=True)
class ReportedVersion:
    """An absent or malformed version satisfies no version predicate."""

    value: Version | None
    boundaries: set[Version | None] | None = field(default=None, compare=False, repr=False)

    def _bound(self, text: str) -> Version:
        bound = parse(text)
        if bound is None:
            raise ValueError(f"Invalid version boundary: {text}")
        if self.boundaries is not None:
            self.boundaries.add(bound)
        return bound

    def at_least(self, minimum: str) -> bool:
        bound = self._bound(minimum)
        return self.value is not None and self.value >= bound

    def below(self, maximum: str) -> bool:
        bound = self._bound(maximum)
        return self.value is not None and self.value < bound

    def in_half_open_range(self, minimum: str, maximum: str) -> bool:
        return self.at_least(minimum) and self.below(maximum)

    def one_of(self, *versions: str) -> bool:
        choices = tuple(map(self._bound, versions))
        if self.boundaries is not None:
            for major, minor, patch in choices:
                carry, following = divmod(patch + 1, 100)
                next_major, next_minor = divmod(minor + carry, 100)
                self.boundaries.add((major + next_major, next_minor, following))
        return self.value in choices
