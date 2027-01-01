"""The lamp's combined read, and the switches and battery that it and the lamp's reports carry."""

from collections.abc import Mapping, Sequence
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, parse, schema_root, serialize_frame
from ..actions import Action
from ..own_protocol import BulkReply, OwnProtocol
from ..part_status import packed_switches
from ..product import Setting
from ..section_colour import SectionColour, WhiteReport
from ..status import Read
from ..vocab import SensorSpec, SwitchSpec
from .speaker import playing

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h6020")
_SWITCH_PADDING = 15


def _phone_command(name: str) -> bytes:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(_WIRE.CommandWrite, root)
    root.body.opcode = _WIRE.CommandOp[name]
    root.body.body = body = child(_WIRE.ZeroBody, root.body)
    body.zeros = [0] * 17
    return serialize_frame(root)


DISCONNECT_SPEAKER = Action(
    "disconnect_speaker",
    partial(_phone_command, "disconnect_speaker"),
    while_reported="phone_connected",
    rearranges=False,
    button=True,
    confirm_start=False,
    upload=None,
)
FORGET_PHONE = Action(
    "forget_phone",
    partial(_phone_command, "forget_phone"),
    while_reported="phone_connected",
    rearranges=False,
    button=True,
    confirm_start=False,
    upload=None,
)


def _switch(numbers: tuple[int, ...], value: int) -> list[bytes]:
    """Turning one on may turn on another with it."""
    frames = []
    for number in numbers if value else numbers[:1]:
        root = _WIRE.Write()
        root.header = schema_root("framing").Prefix.command
        root.body = child(_WIRE.CommandWrite, root)
        root.body.opcode = _WIRE.CommandOp.strip_direction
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
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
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


def speaker_names_query() -> bytes:
    root = _WIRE.SpeakerNamesQuery()
    root.padding = bytes(16)
    return serialize_frame(root)


def _speaker_names(data: bytes) -> Mapping[Any, object]:
    names = parse(_WIRE.SpeakerNames, data)
    return {"speaker_names": (names.lamp, names.phone if names.connected == 1 else "")}


def _switches(m: Resolved, status: Any) -> Mapping[Any, object]:
    values = {name: getattr(status, name, None) for name in SWITCHES if name in m.registers}
    return {name: int(value) for name, value in values.items() if value is not None}


def _phone(status: Any) -> Mapping[Any, object]:
    return {"phone_connected": int(status.phone_connected)}


_NAMES_COMMAND = 6
_LEVELS = ("level_5", "level_1", "level_2", "level_3", "level_4")
_CHARGE = ("charging", "charged", "standby", "energy_saving_standby", *sorted(_LEVELS))
_HEAT = ("normal", "too_hot")


def _battery(battery: Any) -> Mapping[Any, object]:
    """As the reference shows it: charging, then standby, then a full charge, hide the level."""
    if battery.charging:
        charge = "charged" if battery.charged else "charging"
    elif battery.standby or battery.charged:
        charge = "standby" if battery.standby else "charged"
    else:
        charge = _LEVELS[battery.level] if battery.level < len(_LEVELS) else _LEVELS[0]
    return {"battery": charge, "plain_standby": int(battery.plain_standby), "temperature": _HEAT[battery.too_hot]}


def _shown_charge(charge: object, plain_standby: object, energy_saving: object) -> str | None:
    """With energy saving on, the reference shows a standby without the plain bit as energy-saving standby.
    Until energy saving is read, the reference holds it off."""
    if charge == "standby" and not plain_standby and energy_saving:
        return "energy_saving_standby"
    return _option(charge)


def _detail(m: Resolved, detail: Any) -> Mapping[Any, object]:
    kind = getattr(detail.kind, "name", None)
    if kind == "battery":
        return _battery(detail.body)
    if kind != "speaker_status":
        return {}
    return {**_switches(m, detail.body), **_phone(detail.body)}


def _speaker_report(_m: Resolved, report: Any) -> Mapping[Any, object]:
    kind = getattr(report.kind, "name", None)
    if kind == "volume":
        return {"speaker_volume": report.body.level}
    if kind != "playing":
        return {}
    return {**_phone(report.body), **playing(report.body)}


def _option(value: object) -> str | None:
    return value if isinstance(value, str) else None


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


KEPT_PALETTE = SectionColour(_keep_palette, only_steady=False)


OWN_PROTOCOL = OwnProtocol(
    sensors={
        "battery": SensorSpec(
            "battery", _CHARGE, state=_shown_charge, held=("plain_standby", "energy_saving"), enabled_default=True
        ),
        "temperature": SensorSpec("temperature", _HEAT, state=_option, enabled_default=True),
        "speaker_name": SensorSpec(
            "speaker_names",
            (),
            state=lambda names: names[0] if names else None,
            attributes=lambda names: {"connected_phone": names[1] or None} if isinstance(names, tuple) else None,
            enabled_default=True,
        ),
    },
    queries={
        **dict.fromkeys((Read.BULK_STATUS, "device_settings", "battery", "temperature"), combined_query),
        "speaker_names": speaker_names_query,
    },
    bulk_replies={_NAMES_COMMAND: BulkReply("speaker_names", _speaker_names)},
    replies={
        "device_settings": lambda m, status: {
            **packed_switches(m, status),
            **_switches(m, status),
            **_battery(status.battery),
        },
        "player_state": lambda _m, status: {**_phone(status), **playing(status)},
        "speaker_volume": lambda _m, status: {"speaker_volume": status.level},
        "white_noise_switch": lambda _m, status: {"white_noise_enabled": int(status.is_enabled)},
        "detail": _detail,
        "speaker": _speaker_report,
    },
    gathered=_palette,
)
