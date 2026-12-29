"""The packed projection, setting and speaker status."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.writers import standard_queries
from ..own_protocol import OwnProtocol
from ..status import ConnectRead, PartStatus, Read

if TYPE_CHECKING:
    from ..product import Resolved

PROJECTION = 1

_SETTINGS = frozenset(
    {
        "projector_pairing",
        "pairing_prompt",
        "quiet_start",
        "local_sound_enabled",
        "local_sound_playback",
        "dreamview_laser",
    }
)


def _query() -> bytes:
    return standard_queries.query("projection")


def _packed(m: Resolved, data: Any) -> Mapping[Any, object]:
    return {
        ("part", PROJECTION): data.projection_on,
        "bluetooth_speaker": data.bluetooth_speaker,
        "local_sound": data.track,
        "local_volume": data.volume,
        **{name: int(getattr(data, name)) for name in _SETTINGS.intersection(m.registers)},
    }


def _switches(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {"power": data.is_on, ("part", PROJECTION): data.projection_on}


def _audio(_m: Resolved, data: Any) -> Mapping[Any, object]:
    if hasattr(data, "volume"):
        return {"local_volume": data.volume}
    return {
        "local_sound": data.track,
        "local_sound_playback": int(data.local_sound_playback),
        "bluetooth_speaker": data.bluetooth_speaker,
    }


PARTS = PartStatus(
    query=_query,
    replies={Read.PARTS.value: _packed},
    connect=(ConnectRead(Read.PARTS, optional=False, unless_known=False),),
    individual=False,
    remembers_appearance=False,
    lowest_section_level=0,
    confirm=Read.PARTS,
    restore_order="as listed",
)
REPORTS = OwnProtocol(replies={"projection_switches": _switches, "projector_audio": _audio})
