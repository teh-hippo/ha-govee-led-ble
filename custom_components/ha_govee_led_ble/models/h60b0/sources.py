"""Separate writes for the side mask, top position and independent white source."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from itertools import batched
from typing import TYPE_CHECKING, Any

from ...protocol.converters import PERCENT_MAX, KelvinRange, Rgb, segment_mask_lsb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ...protocol.writers import standard_queries
from ..own_protocol import OwnProtocol, OwnSetting
from ..painting import SectionPaint, Sent, one_colour, section_values
from ..part_status import packed_switches
from ..put_back import NOTHING, Look, held_colours, held_levels, joined, whole_brightness
from ..status import PartStatus, Read

if TYPE_CHECKING:
    from ..product import Resolved

_WIRE = schema_root("h60b0")
Light = _WIRE.Light
Setting = _WIRE.SourceSetting
_TOP, _BOTTOM = 1, 3
_REPORTED_KELVIN = KelvinRange(1000, 10000, palette_aliases=False)
_SIDE_SECTIONS = tuple(("colour", n) for n in range(1, 9))
_TOP_SECTION = 9
_GROUP = 4  # sections one painting message names


def _write(source: int, operation: int, value: int, rgb: Rgb | None = None, mask: int = 0) -> bytes:
    root = _WIRE.SourceWrite()
    body = root.body = child(_WIRE.Command, root)
    body.source, body.operation = source, operation
    if rgb is not None:
        body.rgb = rgb_node(body, rgb)
    if operation != Setting.colour:
        body.level = value
    else:
        body.kelvin = value
    if mask:
        body.mask = mask
    body.padding = bytes(body.len_padding)
    return serialize_frame(root)


def _write_group(group: int, colours: Sequence[Rgb]) -> bytes:
    root = _WIRE.SourceWrite()
    body = root.body = child(_WIRE.Command, root)
    body.source, body.group = Light.sections, group
    body.layout = _WIRE.SectionLayout.groups
    body.colours = [rgb_node(body, colour) for colour in (*colours, *[(0, 0, 0)] * (_GROUP - len(colours)))]
    body.padding = bytes(body.len_padding)
    return serialize_frame(root)


def paint_places(m: Resolved, colours: Sequence[SectionPaint]) -> Sent:
    """Every place at once, the side's eight then the top, each white as a plain colour."""
    plain = [one_colour(m, colour) for colour in colours]
    groups = batched(plain, _GROUP, strict=False)
    frames = tuple(_write_group(group, members) for group, members in enumerate(groups, 1))
    return Sent(frames, section_values(plain), None)


def _write_levels(levels: Sequence[int]) -> bytes:
    root = _WIRE.SourceWrite()
    body = root.body = child(_WIRE.Command, root)
    body.source, body.layout, body.levels = Light.sections, _WIRE.SectionLayout.levels, list(levels)
    body.padding = bytes(body.len_padding)
    return serialize_frame(root)


def put_back_sources(m: Resolved, look: Look) -> Sent:
    """Overall brightness; the switches, the off ones first; the lower light's white and level; the ripple; every
    place's colour; every level; then a white top as that white.  What is not known is left out."""
    switch = m.commands.writers.part_enable
    if switch is None:
        raise ValueError(f"{m.sku} with this identity has no switch for each source to put back")
    switches = {("part", part): on for part in _SWITCH_ORDER if type(on := look.held.get(("part", part))) is bool}
    frames = [switch(part, on) for (_name, part), on in sorted(switches.items(), key=lambda item: item[1])]
    kept: dict[Any, object] = dict(switches)
    for key, message in _KEPT:
        if type(value := look.held.get(key)) is int:
            frames.append(message(value))
            kept[key] = value
    colours = [one_colour(m, colour) for colour in held_colours(m, look)]
    levels = held_levels(m, look)
    dimmed = (
        NOTHING
        if levels is None
        else Sent((_write_levels(levels),), {("level", n): level for n, level in enumerate(levels, 1)}, None)
    )
    top = colours[_TOP_SECTION - 1]
    kelvin = m.settable_colour.white_of(top, 1)
    white_top = (
        NOTHING
        if kelvin is None
        else Sent((_write(Light.top, Setting.colour, kelvin, top),), {("colour", _TOP_SECTION): kelvin}, None)
    )
    return joined(
        whole_brightness(m, look), Sent(tuple(frames), kept, None), paint_places(m, colours), dimmed, white_top
    )


def palette(mask: int, value: int, rgb: Rgb | None = None) -> list[bytes]:
    if not 0 < mask <= _WIRE.Positions.top | _WIRE.Positions.side:
        raise ValueError("invalid source positions")
    operation = Setting.brightness if rgb is None else Setting.colour
    frames = [_write(Light.top, operation, value, rgb)] if mask & _WIRE.Positions.top else []
    if side := mask & _WIRE.Positions.side:
        frames.append(_write(Light.side, operation, value, rgb, side))
    return frames


def white(value: int, *, brightness: bool) -> bytes:
    return _write(Light.white, Setting.brightness if brightness else Setting.colour, value)


def ripple(speed: int) -> bytes:
    return _write(Light.top, Setting.ripple, speed)


def _whole_white(m: Resolved, request: Any) -> list[bytes]:
    value, preview = m.commands.kelvin(request.kelvin)
    return [m.settable_colour.write(m.commands.kelvin_direct_rgb, value, preview, 1)]


def _white_level(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    return [white(values["value"], brightness=True)]


def _white_kelvin(m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    return [white(m.commands.kelvin(values["value"])[0], brightness=False)]


def _shows_kelvin(m: Resolved, values: Mapping[str, Any]) -> Mapping[Any, object]:
    return {("white_kelvin", _BOTTOM): m.commands.kelvin(values["value"])[0]}


def _ripple_speed(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    return [ripple(values["value"])]


def _section_colours(m: Resolved, request: Any) -> list[bytes]:
    return [
        frame
        for positions, rgb in request.groups
        for frame in palette(
            segment_mask_lsb(positions, m.segments), m.settable_colour.white_of(rgb, len(positions)) or 0, rgb
        )
    ]


def _section_white(m: Resolved, request: Any) -> list[bytes]:
    value, preview = m.commands.kelvin(request.kelvin)
    return palette(segment_mask_lsb(request.segments, m.segments), value, preview)


def _appearance(m: Resolved, data: Any) -> Mapping[Any, object]:
    white = next(part for part in m.parts if part.key == "bottom").controls.white
    if white is None:
        raise ValueError("the bottom light has no white range")
    low, high = white.kelvin.display_bounds
    return {
        ("ripple_speed", _TOP): data.ripple_speed if data.ripple_speed <= PERCENT_MAX else None,
        ("white_kelvin", _BOTTOM): data.bottom_kelvin if low <= data.bottom_kelvin <= high else None,
        ("white_level", _BOTTOM): data.bottom_level if 1 <= data.bottom_level <= PERCENT_MAX else None,
    }


def shown_sections(latest: Mapping[Any, object]) -> Mapping[Any, object]:
    """The top shows a reported temperature's colour as that temperature; the side does when its sections agree."""
    shown: dict[Any, object] = {}
    if (kelvin := _reported_kelvin(latest.get(("colour", _TOP_SECTION)))) is not None:
        shown["colour", _TOP_SECTION] = kelvin
    side = {latest.get(key) for key in _SIDE_SECTIONS}
    if len(side) == 1 and (kelvin := _reported_kelvin(side.pop())) is not None:
        shown.update(dict.fromkeys(_SIDE_SECTIONS, kelvin))
    return shown


def _reported_kelvin(colour: object) -> int | None:
    return _REPORTED_KELVIN.kelvin_of(colour) if isinstance(colour, tuple) else None


def _mode_appearance(m: Resolved, reply: Any) -> Mapping[Any, object]:
    appearance = getattr(reply.mode_body, "appearance", None)
    return {} if appearance is None else _appearance(m, appearance)


OWN_PROTOCOL = OwnProtocol(
    settings={
        "white_kelvin": OwnSetting(_white_kelvin, _shows_kelvin, confirm=Read.PARTS),
        "white_level": OwnSetting(
            _white_level, lambda _, values: {("white_level", _BOTTOM): values["value"]}, confirm=Read.PARTS
        ),
        "ripple_speed": OwnSetting(
            _ripple_speed, lambda _, values: {("ripple_speed", _TOP): values["value"]}, confirm=Read.PARTS
        ),
    },
    commands={
        "Colour": lambda m, request: [m.settable_colour.plain(request.rgb, 1)],
        "ColourTemp": _whole_white,
        "SegmentColour": _section_colours,
        "SegmentColourTemp": _section_white,
        "SegmentBrightness": lambda m, request: palette(
            segment_mask_lsb(request.segments, m.segments), request.percent
        ),
    },
    replies={
        "source_parts": lambda m, reply: _appearance(m, reply.appearance),
        "colour_mode": _mode_appearance,
    },
)


def _switches_query() -> bytes:
    return standard_queries.query(_SWITCHES)


def _switches(m: Resolved, data: Any) -> Mapping[Any, object]:
    return packed_switches(m, data.switches)


def _keep_one_on(switches: Sequence[bool], on: bool) -> str | None:
    return "Cannot turn off the last light source" if not on and switches.count(True) == 1 else None


def _two_at_most(switches: Sequence[bool], on: bool) -> str | None:
    if on and switches.count(False) == 1:
        return "Cannot turn on a third light source"
    return _keep_one_on(switches, on)


_SWITCHES = "source_parts"
_SWITCH_ORDER = (3, 1, 2)
_KEPT = (
    (("white_kelvin", _BOTTOM), lambda kelvin: white(kelvin, brightness=False)),
    (("white_level", _BOTTOM), lambda level: white(level, brightness=True)),
    (("ripple_speed", _TOP), ripple),
)
PARTS = PartStatus(
    query=_switches_query,
    replies={_SWITCHES: _switches},
    combined={_SWITCHES: _switches},
    refuses=_two_at_most,
    remembers_appearance=True,
    put_back={
        ("white_kelvin", _BOTTOM): "white_kelvin",
        ("white_level", _BOTTOM): "white_level",
        ("ripple_speed", _TOP): "ripple_speed",
    },
    individual=False,
    wakes_alone=False,
    confirm=Read.PARTS,
)
PARTS_WITH_EXCHANGE = replace(PARTS, refuses=_keep_one_on)
