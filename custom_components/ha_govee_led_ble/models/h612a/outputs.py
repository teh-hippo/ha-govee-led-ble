"""The controller drives two outputs and counts the lights and sections on each."""

from typing import Any

from ..status import SectionsToRead


def _on_both(count: Any) -> int:
    if sections := int(count.first_sections + count.second_sections):
        return sections
    return 1 if count.first_count and count.second_count else 0


SECTIONS_TO_READ = SectionsToRead(_on_both, otherwise=10)
