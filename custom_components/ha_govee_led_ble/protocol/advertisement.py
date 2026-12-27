"""The protocol IDs a lamp advertises; the layout is blocks/advertisement.ksy."""

import io
from collections.abc import Mapping
from typing import Any, NamedTuple

from kaitaistruct import KaitaiStream

from . import load_generated_class

Advertisement = load_generated_class("advertisement", "Advertisement")
MAGIC = b"\x88\xec"
_COMPANY_ID_SIZE = 2


class ProtocolId(NamedTuple):
    """Two numbers the lamp reports: its protocol type and protocol code, written `type/code`."""

    protocol_type: int
    protocol_code: int

    def __str__(self) -> str:
        return f"{self.protocol_type}/{self.protocol_code}"


def advertisements(manufacturer_data: Mapping[int, bytes]) -> list[Any]:
    """Recognised manufacturer records; malformed entries stay unknown."""
    found = (_read(company_id, payload) for company_id, payload in manufacturer_data.items())
    return [parsed for parsed in found if parsed is not None and parsed.magic == MAGIC]


def read_advertisement(manufacturer_data: Mapping[int, bytes]) -> tuple[ProtocolId | None, bool | None]:
    """The first (type, code) pair in manufacturer-data order and whether any `88 ec` record sets the encryption flag
    (None without such a record). Broadcast version 0 carries no pair; later records never override the first."""
    records = advertisements(manufacturer_data)
    pair = next(
        (ProtocolId(parsed.protocol_type, parsed.protocol_code) for parsed in records if parsed.broadcast_version != 0),
        None,
    )
    return pair, any(parsed.encrypted for parsed in records) if records else None


def protocol_id(manufacturer_data: Mapping[int, bytes]) -> ProtocolId | None:
    return read_advertisement(manufacturer_data)[0]


def _read(company_id: int, payload: bytes) -> Any:
    # Home Assistant supplies the first two bytes as the dictionary key.
    record = company_id.to_bytes(_COMPANY_ID_SIZE, "little") + bytes(payload)
    parsed = Advertisement(KaitaiStream(io.BytesIO(record)))
    try:
        parsed._read()
    except EOFError:  # too short to be ours
        return None
    return parsed
