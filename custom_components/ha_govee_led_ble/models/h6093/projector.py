"""Projection settings, appearance and scenes."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import partial
from typing import Any

from ...protocol.converters import PERCENT_MAX, brightness_percent
from ...protocol.frame import child, parse, parse_exact, parse_partly, rgb_node, schema_root, serialize, serialize_frame
from ...protocol.transport import Transfer, Upload, fragment_byte_indexed
from ..actions import Action
from ..appearance import Appearance, AppearanceControl, AppearanceEdit, LightSource, SettingEdit, SourceEdit
from ..product import Setting
from ..status import Read
from ..upload_terms import UploadTerms
from ..vocab import NumberSpec, SelectSpec, SwitchSpec
from .status import PROJECTION

Wire = schema_root("h6093")
_MAX_COLOURS = 8
_RGB_SIZE = 3
_CHANNELS_OFFSET = 12  # the settings and the split flag, before the first colour list


_SPLIT = "aurora_channels"
STARS = LightSource("stars", "star_brightness")
AURORA = LightSource("aurora", "aurora_brightness", colour="aurora_rgb")
# The two channels have their own colours and share the aurora's brightness.
CHANNELS = {
    key: LightSource(key, "aurora_brightness", colour=f"{key}_rgb", shown_when={"aurora": True, _SPLIT: 1})
    for key in ("coarse_aurora", "fine_aurora")
}
_CHANNEL_BODIES = {"coarse_aurora": "coarse", "fine_aurora": "fine"}
# Each control's name, and the body field it shows and writes.
_FIELDS = {
    "flicker": "flicker",
    "flicker_speed": "flicker_speed",
    "movement": "movement",
    "movement_speed": "movement_speed",
    "aurora_flow_speed": "aurora_speed",
    "aurora_change_type": "pattern",
    "aurora_effect_speed": "effect_speed",
}
_SWITCHED = ("flicker", "movement")


def _control(spec: SwitchSpec | SelectSpec | NumberSpec, **shown_when: object) -> AppearanceControl:
    return AppearanceControl(spec, shown_when)


def _number(name: str, low: int) -> NumberSpec:
    return NumberSpec(Read.APPEARANCE, register=name, bounds=(low, PERCENT_MAX), enabled_default=True)


CONTROLS = {
    "flicker": _control(
        SwitchSpec(
            "flicker",
            visible_default=True,
            reported_in="flicker",
        ),
        stars=True,
    ),
    "flicker_speed": _control(_number("flicker_speed", 1), stars=True, flicker=True),
    "movement": _control(
        SwitchSpec(
            "movement",
            visible_default=True,
            reported_in="movement",
        ),
        stars=True,
    ),
    "movement_speed": _control(_number("movement_speed", 1), stars=True, movement=True),
    "aurora_flow_speed": _control(_number("aurora_flow_speed", 0), aurora=True),
    "aurora_change_type": _control(
        SelectSpec(
            "aurora_change_type",
            tuple((name, Wire.LightPattern[name].value) for name in ("gradient", "breathe", "rainbow", "twinkle")),
            title="aurora_change_type",
            visible_default=True,
            enabled_default=True,
            reported_in="aurora_change_type",
        ),
        aurora=True,
    ),
    "aurora_effect_speed": _control(_number("aurora_effect_speed", 0), aurora=True),
}
CHANNEL_CONTROL = {
    _SPLIT: _control(
        SelectSpec(
            _SPLIT,
            (("unified", 0), ("split", 1)),
            title=_SPLIT,
            visible_default=True,
            enabled_default=True,
            reported_in=_SPLIT,
        ),
        aurora=True,
    )
}


def _colour(palette: Any) -> tuple[int, int, int] | None:
    colours = [(rgb.red, rgb.green, rgb.blue) for rgb in palette.colours if rgb.red or rgb.green or rgb.blue]
    return colours[0] if len(colours) == 1 else None


def _controls(body: Any) -> dict[str, object]:
    return {
        name: bool(getattr(body, field)) if name in _SWITCHED else getattr(body, field)
        for name, field in _FIELDS.items()
    }


def observed(data: bytes) -> dict[str, object]:
    body = parse(Wire.ReportedAppearance, data, root=Wire())
    return {
        "appearance": data,
        **_controls(body),
        "stars": body.stars > 0,
        "star_brightness": brightness_percent(body.star_brightness),
        "aurora": body.aurora > 0,
        "aurora_brightness": brightness_percent(body.brightness),
        "aurora_rgb": _colour(body),
    }


def remembered_observed(data: bytes) -> dict[str, object]:
    body = parse(Wire.Appearance, data, True, True, root=Wire())
    return {
        "appearance": data,
        **_controls(body),
        "stars": body.stars > 0,
        "star_brightness": body.star_brightness,
        "aurora": body.aurora > 0,
        "aurora_brightness": body.brightness,
        # Split channels are not sent the unified colours.
        "aurora_rgb": None if body.split else _colour(body.unified),
        _SPLIT: body.split,
        **{key: bool(getattr(body, name).enabled) for key, name in _CHANNEL_BODIES.items()},
        **{f"{key}_rgb": _colour(getattr(body, name)) for key, name in _CHANNEL_BODIES.items()},
    }


def _set_colour(palette: Any, colour: tuple[int, int, int]) -> int:
    """Replace the list and return how many bytes the body gains."""
    gained = (1 - int(palette.num_colours)) * _RGB_SIZE
    palette.num_colours, palette.colours = 1, [rgb_node(palette, colour)]
    return gained


def _edit_source(body: Any, request: SourceEdit) -> int:
    stars = request.source == STARS.key
    channel = _CHANNEL_BODIES.get(request.source)
    if request.colour is not None and (stars or (not channel and body.kept and body.split)):
        raise ValueError("stars have no colour palette" if stars else "set the colour of each split channel")
    if not channel and not request.enabled and not (body.aurora if stars else body.stars):
        raise ValueError("turn off projection instead of disabling the last active source")
    level = (
        request.brightness if request.brightness is not None else (body.star_brightness if stars else body.brightness)
    )
    if request.enabled and not 1 <= level <= PERCENT_MAX:
        raise ValueError("set an explicit projector source brightness")
    palette = getattr(body, channel) if channel else body.unified
    if channel:
        palette.enabled, body.brightness = int(request.enabled), level
    elif stars:
        body.stars, body.star_brightness = int(request.enabled), level
    else:
        body.aurora, body.brightness = int(request.enabled), level
    return 0 if request.colour is None else _set_colour(palette, request.colour)


def _edit_setting(body: Any, request: SettingEdit) -> None:
    if request.name == _SPLIT and body.kept:
        body.split = request.value
        return
    spec = CONTROLS[request.name].spec
    if isinstance(spec, NumberSpec) and spec.bounds and not spec.bounds[0] <= request.value <= spec.bounds[1]:
        raise ValueError(f"{request.name} is out of range")
    setattr(body, _FIELDS[request.name], request.value)


def _black_last(data: bytes) -> bytes:
    """The reported look as it is sent back: black colours last, or left out where the report was cut short."""
    body = parse(Wire.ReportedAppearance, data, root=Wire())
    lit = [rgb for rgb in body.colours if rgb.red or rgb.green or rgb.blue]
    black = [rgb for rgb in body.colours if rgb not in lit]
    before = len(body.colours) * _RGB_SIZE + len(body.opaque_tail)
    if len(body.colours) < body.num_colours:
        black, body.opaque_tail = [], b""
        body.num_colours = len(lit)
    body.colours = [*lit, *black]
    return serialize(body, len(data) - before + len(body.colours) * _RGB_SIZE + len(body.opaque_tail))


def edit(data: bytes, request: AppearanceEdit, *, kept: bool = False) -> bytes:
    """Protocol 1/1 edits the look the lamp reported; 1/2 and 2/1 edit the copy last edited."""
    if not kept:
        data = _black_last(data)
    body, error = parse_partly(Wire.Appearance, data, kept, kept, root=Wire())
    if error:
        raise ValueError("invalid projector appearance for editing") from error
    if not 1 <= body.unified.num_colours <= _MAX_COLOURS or (body.stars and body.star_brightness > PERCENT_MAX):
        raise ValueError("invalid projector appearance for editing")
    length = len(data)
    if isinstance(request, SettingEdit):
        _edit_setting(body, request)
    elif isinstance(request, SourceEdit):
        length += _edit_source(body, request)
    return serialize(body, length)


def sent(data: bytes) -> bytes:
    """The body the lamp takes from the kept copy: the two channels or the unified colours, as chosen."""
    body = parse(Wire.Appearance, data, True, True, root=Wire())
    unified = 1 + body.unified.num_colours * _RGB_SIZE
    return data[:-unified] if body.split else data[:_CHANNELS_OFFSET] + data[-unified:]


def setting(selector: int, enabled: int) -> bytes:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.projection
    command.body = child(Wire.Setting, command)
    command.body.selector = selector
    command.body.enabled = enabled
    command.body.padding = [0] * 15
    return serialize_frame(command)


def disconnect_speaker() -> bytes:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.disconnect_speaker
    command.body = child(Wire.Empty, command)
    command.body.padding = [0] * 17
    return serialize_frame(command)


def appearance_query() -> bytes:
    query = Wire.AppearanceQuery()
    query.body = child(Wire.AppearanceRequest, query)
    query.body.padding = [0] * 15
    return serialize_frame(query)


def activate(body: bytes) -> list[bytes]:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.multi
    command.body = child(Wire.Activation, command)
    command.body.subtype = Wire.UploadKind.appearance
    command.body.padding = [0] * 16
    return [*fragment_byte_indexed(command.body.subtype, body), serialize_frame(command)]


def activate_kept(data: bytes) -> list[bytes]:
    return activate(sent(data))


def speeds(param: bytes, settings: Sequence[Mapping[str, Sequence[int]]]) -> bytes:
    body = parse_exact(Wire.Scene, param, root=Wire())
    for record, values in zip(body.layers, settings, strict=False):
        layer = record.body
        layer.movement, coarse, fine = values["aurora"]
        flicker, movement = values["stars"]
        if layer.coarse.enabled:
            layer.coarse.speed = coarse
        if hasattr(layer, "fine") and layer.fine.enabled:
            layer.fine.speed = fine
        if layer.flicker:
            layer.flicker_speed = flicker
        if layer.moving:
            # The reference writes the second star value to flicker too.
            layer.flicker_speed = movement
    return serialize(body, len(param))


def scene(param: bytes) -> Upload:
    if not param.startswith(Wire.Scene.marker) or not param[1:]:
        raise ValueError("missing projector scene body")
    parse_exact(Wire.Scene, param, root=Wire())
    return Upload(
        Wire.UploadKind.scene,
        param[1:],
        Transfer.BYTE_INDEX,
    )


DISCONNECT_SPEAKER = Action(
    "disconnect_speaker",
    disconnect_speaker,
    while_reported="bluetooth_speaker",
    rearranges=False,
    button=True,
    confirm_start=False,
    upload=None,
)
SWITCHES = {
    name: Setting(
        name,
        writer=partial(setting, selector),
        spec=SwitchSpec(name, visible_default=visible, reported_in=Read.PARTS),
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    )
    for name, selector, visible in (
        ("projector_pairing", 2, False),
        ("pairing_prompt", 3, True),
        ("quiet_start", 4, True),
        ("dreamview_laser", 7, True),
    )
}
APPEARANCE = Appearance(
    (STARS, AURORA),
    editable={"power": True, ("part", PROJECTION): True},
    mode=("appearance", None),
    reads=(Read.POWER, Read.PARTS, Read.COLOUR_MODE),
    query=appearance_query,
    observe=observed,
    edit=edit,
    activate=activate,
    upload=UploadTerms("status", before_write_interval=0.0),
    confirm_start=True,
    look_gap=0.015,
    controls=CONTROLS,
)
# Stars, flicker and movement on; aurora green and blue, unsplit; then the colours the channels start with.
_UNEDITED = bytes.fromhex(
    "01 64 01 5a 01 5a 01 0a 64 01 32 0001 02 00 ff 00 00 00 ff01 01 ff ff ff02 00 ff 00 00 00 ff"
)
# Later protocols do not report their appearance, so edits change the copy last edited, as the reference does.
APPEARANCE_SPLIT = replace(
    APPEARANCE,
    sources=(STARS, AURORA, *CHANNELS.values()),
    observe=remembered_observed,
    edit=partial(edit, kept=True),
    activate=activate_kept,
    remembered=lambda: _UNEDITED,
    controls=CONTROLS | CHANNEL_CONTROL,
)
