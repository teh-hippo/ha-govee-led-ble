"""H60A4 requests its state, identity and sections together."""

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ...protocol.writers import bulk_status
from ..own_protocol import OwnProtocol
from ..status import Read

if TYPE_CHECKING:
    from ..product import Resolved


def _read_status() -> bytes:
    return bulk_status.query((Read.POWER_ON_BEHAVIOUR, Read.PARTS, Read.SEGMENTS))


def _active_white(model: Resolved, records: Sequence[Any]) -> Mapping[tuple[str, int], object]:
    """The mode record gives the active whole-lamp CCT; section RGB is the retained palette.

    In white mode the lamp does not rewrite its RGB palette. A later section-colour
    write selects RGB again, and the next combined reply supplies that palette.
    """
    for record in records:
        if getattr(record.domain, "name", None) != Read.COLOUR_MODE:
            continue
        body = record.body
        if getattr(body.mode, "name", None) == "static" and (kelvin := getattr(body.mode_body, "kelvin", 0)) > 0:
            return {("colour", n): kelvin for n in range(1, model.segments + 1)}
    return {}


COMBINED_STATUS = OwnProtocol(
    queries=dict.fromkeys((Read.BULK_STATUS, Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS), _read_status),
    gathered=_active_white,
)
