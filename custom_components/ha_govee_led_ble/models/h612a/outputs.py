"""The controller drives two outputs and counts the lights and sections on each."""

from typing import Any

from ..geometry import capped_or_none, capped_or_normal
from ..status import SectionsToRead


def _on_both(count: Any) -> int:
    if sections := int(count.first_sections + count.second_sections):
        return sections
    return 1 if count.first_count and count.second_count else 0


SECTIONS_TO_READ = SectionsToRead(_on_both, otherwise=10)


def usable_count(reported: int | None, limit: int, normal: int) -> int:
    """Zero is not a count here, but a negative one leaves no lights."""
    rule = capped_or_none if reported else capped_or_normal
    return rule(reported, limit, normal)
