"""The protocol IDs a lamp advertises; the layout is blocks/advertisement.ksy."""

import io
from collections.abc import Mapping
from typing import Any

from kaitaistruct import KaitaiStream

from . import load_generated_class

Advertisement = load_generated_class("advertisement", "Advertisement")
MAGIC = b"\x88\xec"
_COMPANY_ID_SIZE = 2  # HA strips the company ID the schema starts with


def protocol_ids(manufacturer_data: Mapping[int, bytes]) -> frozenset[tuple[int, int]]:
    """Every (type, code) pair in the manufacturer data; broadcast version 0 carries none."""
    found = (_read(company_id, payload) for company_id, payload in manufacturer_data.items())  # HA keys are u16
    return frozenset(
        (parsed.protocol_type, parsed.protocol_code)
        for parsed in found
        if parsed is not None and parsed.magic == MAGIC and parsed.broadcast_version != 0
    )


def _read(company_id: int, payload: bytes) -> Any:
    parsed = Advertisement(KaitaiStream(io.BytesIO(company_id.to_bytes(_COMPANY_ID_SIZE, "little") + bytes(payload))))
    try:
        parsed._read()
    except EOFError:  # too short to be ours
        return None
    return parsed
