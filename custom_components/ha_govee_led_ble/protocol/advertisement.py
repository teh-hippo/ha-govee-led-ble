"""The protocol IDs a lamp advertises; the layout is blocks/advertisement.ksy."""

import io
from collections.abc import Mapping
from typing import Any, NamedTuple

from kaitaistruct import KaitaiStream

from . import load_generated_class

Advertisement = load_generated_class("advertisement", "Advertisement")
MAGIC = b"\x88\xec"
_COMPANY_ID_SIZE = 2  # HA strips the company ID the schema starts with


class ProtocolId(NamedTuple):
    """Two numbers the lamp reports: its protocol type and protocol code, written `type/code`."""

    protocol_type: int
    protocol_code: int

    def __str__(self) -> str:
        return f"{self.protocol_type}/{self.protocol_code}"


def advertisements(manufacturer_data: Mapping[int, bytes]) -> list[Any]:
    """Recognised manufacturer records; malformed entries stay unknown."""
    found = (_read(company_id, payload) for company_id, payload in manufacturer_data.items())  # HA keys are u16
    return [parsed for parsed in found if parsed is not None and parsed.magic == MAGIC]


def read_advertisement(manufacturer_data: Mapping[int, bytes]) -> tuple[frozenset[ProtocolId], bool]:
    """Every (type, code) pair and whether any `88 ec` record sets the encryption flag."""
    records = advertisements(manufacturer_data)
    ids = frozenset(
        ProtocolId(parsed.protocol_type, parsed.protocol_code) for parsed in records if parsed.broadcast_version != 0
    )
    return ids, any(parsed.encrypted for parsed in records)


def protocol_ids(manufacturer_data: Mapping[int, bytes]) -> frozenset[ProtocolId]:
    """Every (type, code) pair in the manufacturer data; broadcast version 0 carries none."""
    return read_advertisement(manufacturer_data)[0]


def _read(company_id: int, payload: bytes) -> Any:
    parsed = Advertisement(KaitaiStream(io.BytesIO(company_id.to_bytes(_COMPANY_ID_SIZE, "little") + bytes(payload))))
    try:
        parsed._read()
    except EOFError:  # too short to be ours
        return None
    return parsed
