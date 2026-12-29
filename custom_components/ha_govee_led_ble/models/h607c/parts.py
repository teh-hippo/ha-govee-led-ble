"""The pole and base switches, reported with the device information."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.writers import parts
from ..part_status import packed_switches
from ..status import PartStatus, Read
from ..vocab import ACK

if TYPE_CHECKING:
    from ..product import Resolved


def _switches(m: Resolved, data: Any) -> Mapping[Any, object] | None:
    return packed_switches(m, data.status.switches) if hasattr(data, "status") else None


PARTS = PartStatus(
    query=parts.device_info,
    replies={Read.HARDWARE.value: _switches},
    individual=True,
    remembers_appearance=False,
    lowest_section_level=0,
    confirm=ACK,
    restore_order="as listed",
)
