"""The main and back light switches, reported with the sections and settings."""

from collections.abc import Mapping
from typing import Any

from ...protocol.writers import bulk_status, standard_queries
from ..own_protocol import OwnProtocol
from ..part_status import listed_switches, packed_switches
from ..status import ConnectRead, PartStatus, Read
from ..vocab import READ_BY_NAME

_SWITCHES = "indexed_parts"


def _ignored(_m: Any, _data: Any) -> Mapping[Any, object]:
    return {}


def _settings_and_sections() -> bytes:
    return bulk_status.query((Read.POWER_ON_BEHAVIOUR, _SWITCHES, Read.GRADUAL, Read.SEGMENTS))


def _switches_only() -> bytes:
    return bulk_status.query((_SWITCHES,))


def _sections() -> bytes:
    return standard_queries.segments(1)


OWN_PROTOCOL = OwnProtocol(
    queries={Read.BULK_STATUS: _settings_and_sections, Read.PARTS: _switches_only, Read.SEGMENTS: _sections}
)
PARTS = PartStatus(
    replies={_SWITCHES: listed_switches},
    combined={_SWITCHES: packed_switches, Read.PARTS.value: _ignored},
    connect=(ConnectRead(Read.BULK_STATUS, optional=False, unless_known=False),),
    remembers_appearance=True,
    individual=False,
    lowest_section_level=0,
    query=READ_BY_NAME,
    confirm=Read.PARTS,
    restore_order="as listed",
)
