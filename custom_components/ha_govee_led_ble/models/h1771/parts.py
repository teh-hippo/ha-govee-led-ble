"""The main and back light switches, reported with the sections and settings."""

from collections.abc import Mapping
from typing import Any

from ..part_status import listed_switches, packed_switches
from ..status import ConnectRead, PartStatus, Read

_SWITCHES = "indexed_parts"


def _ignored(_m: Any, _data: Any) -> Mapping[Any, object]:
    return {}


PARTS = PartStatus(
    replies={_SWITCHES: listed_switches},
    combined={_SWITCHES: packed_switches, Read.PARTS.value: _ignored},
    connect=(ConnectRead(Read.BULK_STATUS),),
    bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS, Read.GRADUAL, Read.SEGMENTS}),
    combined_name=_SWITCHES,
    combined_only=True,
    remembers_appearance=True,
)
