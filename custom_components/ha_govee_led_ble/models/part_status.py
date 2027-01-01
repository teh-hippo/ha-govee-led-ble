"""Switch layouts and settling rules shared by lamps with separately switched parts."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ..protocol.writers import standard_queries
from .status import PartStatus

if TYPE_CHECKING:
    from .product import Resolved
    from .vocab import Evidence


def packed_switches(model: Resolved, status: Any) -> Mapping[Any, object]:
    """Whole power and one flag for each part."""
    return {
        "power": bool(status.is_on),
        **{("part", part.enable): bool(getattr(status, f"part_{part.enable}")) for part in model.parts},
    }


def listed_switches(model: Resolved, data: Any) -> Mapping[Any, object]:
    return {("part", part.enable): bool(data.parts[part.enable].enabled) for part in model.parts}


def _indexed_query() -> bytes:
    return standard_queries.query("indexed_parts")


def individual_switches(
    *,
    wakes_alone: bool,
    remembers_appearance: bool,
    confirm: Evidence,
) -> PartStatus:
    """Each part has its own switch, read from the indexed reply."""
    return PartStatus(
        query=_indexed_query,
        replies={"indexed_parts": listed_switches},
        individual=True,
        wakes_alone=wakes_alone,
        remembers_appearance=remembers_appearance,
        confirm=confirm,
    )
