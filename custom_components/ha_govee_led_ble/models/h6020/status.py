"""The lamp's combined read, and the speaker and touch switches that it and the speaker report carry."""

from collections.abc import Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, parse, schema_root, serialize_frame
from ...protocol.writers import standard_commands
from ..actions import Action
from ..own_protocol import OwnProtocol
from ..part_status import packed_switches
from ..product import Setting
from ..section_colour import SectionColour, WhiteReport
from ..status import Read
from ..vocab import SwitchSpec

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h6020")
_SWITCH_PADDING = 15
DISCONNECT_SPEAKER = Action(
    "disconnect_speaker", partial(standard_commands.signal, "disconnect_speaker"), while_reported="phone_connected"
)


def _switch(numbers: tuple[int, ...], value: int) -> list[bytes]:
    """Turning one on may turn on another with it."""
    commands = schema_root("standard_commands")
    frames = []
    for number in numbers if value else numbers[:1]:
        root = _WIRE.Write()
        root.header = schema_root("framing").Prefix.command
        root.body = child(_WIRE.CommandWrite, root)
        root.body.opcode = commands.CommandOp.strip_direction
        root.body.body = body = child(_WIRE.SwitchCmd, root.body)
        body.selector, body.value, body.padding = number, value, [0] * _SWITCH_PADDING
        frames.append(serialize_frame(root))
    return frames


_HIDDEN = (
    "speaker_pairing",
    "pairing_sound",
    "pairing_effect",
    "silent_power_up",
    "indicator_light",
    "shield_mode",
    "touch_wake",
)
SWITCHES = {
    name: Setting(
        name,
        writer=partial(_switch, numbers),
        spec=SwitchSpec(name, visible_default=name not in _HIDDEN, reported_in="device_settings"),
    )
    for name, numbers in {
        "bluetooth_speaker": (6, 2),
        "speaker_pairing": (2,),
        "pairing_sound": (3,),
        "pairing_effect": (4,),
        "silent_power_up": (5,),
        "energy_saving": (7,),
        "indicator_light": (8,),
        "shield_mode": (9,),
        "touch_key": (10,),
        "touch_wake": (11,),
    }.items()
}


def combined_query() -> bytes:
    root = _WIRE.DeviceSettingsQuery()
    root.body = child(_WIRE.DeviceSettingsQueryBody, root)
    return serialize_frame(root)


def _switches(m: Resolved, status: Any) -> Mapping[Any, object]:
    values = {name: getattr(status, name, None) for name in SWITCHES if name in m.registers}
    return {name: int(value) for name, value in values.items() if value is not None}


def _phone(status: Any) -> Mapping[Any, object]:
    return {"phone_connected": int(status.phone_connected)}


def _speaker(m: Resolved, detail: Any) -> Mapping[Any, object]:
    if getattr(detail.kind, "name", None) != "speaker_status":
        return {}
    return {**_switches(m, detail.body), **_phone(detail.body)}


def _palette(m: Resolved, records: Sequence[Any]) -> Mapping[Any, object]:
    """The combined reply cuts one section list into numbered pieces."""
    pieces = [record.body.payload for record in records if getattr(record.domain, "name", None) == "section_chunk"]
    try:
        sections = parse(_WIRE.PackedSections, b"".join(pieces)).segments
    except EOFError:
        return {}
    if len(sections) != m.segments:
        return {}
    fields: dict[tuple[str, int], object] = {}
    for n, section in enumerate(sections, 1):
        fields["level", n] = section.brightness
        fields["colour", n] = (section.colour.red, section.colour.green, section.colour.blue)
    return fields


def _keep_palette(white: WhiteReport) -> Mapping[Any, object]:
    """Section pages change levels only; the palette is the combined reply's until the temperature changes."""
    if white.combined and white.reported:
        return white.reported
    if white.kelvin == white.previous:
        return {key: white.shown(key) for key in white.keys}
    return dict.fromkeys(white.keys, white.kelvin)


KEPT_PALETTE = SectionColour(_keep_palette)


OWN_PROTOCOL = OwnProtocol(
    queries=dict.fromkeys((Read.BULK_STATUS, "device_settings"), combined_query),
    replies={
        "device_settings": lambda m, status: {**packed_switches(m, status), **_switches(m, status)},
        "player_state": lambda _m, status: _phone(status),
        "detail": _speaker,
    },
    gathered=_palette,
)
