"""Separate writes for the side mask, top position and independent white source."""

from collections.abc import Mapping
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any

from ...protocol import load_generated_class
from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import child, rgb_node, serialize, serialize_frame
from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers import standard_queries
from ...protocol.writers.effect_bodies import Subtype
from ..own_protocol import OwnProtocol
from ..part_status import packed_switches
from ..sources import SourceCommands
from ..status import PartStatus

if TYPE_CHECKING:
    from ..product import Resolved

Sources = load_generated_class("source_parts", "SourceParts")
Fade = load_generated_class("source_fade", "SourceFade")
Light = Sources.Light
Setting = Sources.Setting


def _write(source: int, operation: int, value: int, rgb: Rgb | None = None, mask: int = 0) -> bytes:
    root = Sources()
    body = root.body = child(Sources.Command, root)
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


def palette(mask: int, value: int, rgb: Rgb | None = None) -> list[bytes]:
    if not 0 < mask <= Sources.Positions.top | Sources.Positions.side:
        raise ValueError("invalid source positions")
    operation = Setting.brightness if rgb is None else Setting.colour
    frames = [_write(Light.top, operation, value, rgb)] if mask & Sources.Positions.top else []
    if side := mask & Sources.Positions.side:
        frames.append(_write(Light.side, operation, value, rgb, side))
    return frames


def white(value: int, *, brightness: bool) -> bytes:
    return _write(Light.white, Setting.brightness if brightness else Setting.colour, value)


def ripple(speed: int) -> bytes:
    return _write(Light.top, Setting.ripple, speed)


def _palette(parent: Any, speed: int, colours: tuple[Rgb, ...]) -> Any:
    palette = child(Fade.Palette, parent)
    palette.speed, palette.num_colours = speed, len(colours)
    palette.colours = [rgb_node(palette, colour) for colour in colours]
    return palette


def fade(target: str, speed: int, colours: tuple[Rgb, ...], *, sections: bool) -> list[bytes]:
    root = Fade()
    root.padding = []
    palette_size = 2 + 3 * len(colours)
    if sections:
        if target not in {"top", "side"}:
            raise ValueError("section fades target the top or side")
        top = target == "top"
        body = root.body = child(Fade.Sections, root)
        body.top = child(Fade.Ripple, body)
        body.top.flow_speed, body.top.enabled = 50, int(top)
        body.side = child(Fade.SideZone, body)
        body.side.family = 1 if top else 2
        if top:
            body.top.family = Fade.Ripple.fixed_family
            body.top.fade = _palette(body.top, speed, colours)
        else:
            body.side.fade = _palette(body.side, speed, colours)
        body.len_top = 4 + palette_size if top else 3
        body.len_side = 1 if top else 1 + palette_size
        root.layout = body.len_top + body.len_side + 4
        size = root.layout + 2
    else:
        if target == "side":
            root.layout = 13
            body = root.body = child(Fade.Advanced, root)
            body.len_side = 1 + palette_size
            whole = body.side = child(Fade.Whole, body)
            size = 5 + body.len_side
        elif target == "whole":
            root.layout = 1
            whole = root.body = child(Fade.Whole, root)
            size = 2 + palette_size
        else:
            raise ValueError("legacy fades target the whole lamp or side")
        whole.fade = _palette(whole, speed, colours)
    return fragment_byte_indexed(Subtype.native_layers, serialize(root, size))


def _whole_white(m: Resolved, request: Any) -> list[bytes]:
    value, preview = m.commands.kelvin(request.kelvin)
    return [m.commands.writers.static_colour(m.commands.kelvin_direct_rgb, value, preview, 1)]


def _white_source(m: Resolved, request: Any) -> list[bytes]:
    if request.level is not None:
        return [white(request.level, brightness=True)]
    return [white(m.commands.kelvin(request.kelvin or 0)[0], brightness=False)]


def _section_colours(m: Resolved, request: Any) -> list[bytes]:
    return [
        frame for positions, rgb in request.groups for frame in palette(m.commands.mask(positions, m.segments), 0, rgb)
    ]


def _section_white(m: Resolved, request: Any) -> list[bytes]:
    value, preview = m.commands.kelvin(request.kelvin)
    return palette(m.commands.mask(request.segments, m.segments), value, preview)


def _appearance(m: Resolved, data: Any) -> Mapping[Any, object]:
    white = next(part for part in m.parts if part.key == "bottom").controls.white
    if white is None:
        raise ValueError("the bottom light has no white range")
    low, high = white.kelvin.display_bounds
    return {
        ("ripple_speed", 1): data.ripple_speed if data.ripple_speed <= PERCENT_MAX else None,
        ("white_kelvin", 3): data.bottom_kelvin if low <= data.bottom_kelvin <= high else None,
        ("white_level", 3): data.bottom_level if 1 <= data.bottom_level <= PERCENT_MAX else None,
    }


def _mode_appearance(m: Resolved, reply: Any) -> Mapping[Any, object]:
    appearance = getattr(reply.mode_body, "appearance", None)
    return {} if appearance is None else _appearance(m, appearance)


OWN_PROTOCOL = OwnProtocol(
    commands={
        "Colour": lambda m, request: [m.commands.writers.static_colour(request.rgb, 0, (0, 0, 0), 1)],
        "ColourTemp": _whole_white,
        "RippleSpeed": lambda _, request: [ripple(request.speed)],
        "WhiteSource": _white_source,
        "SegmentColour": _section_colours,
        "SegmentColourTemp": _section_white,
        "SegmentBrightness": lambda m, request: palette(m.commands.mask(request.segments, m.segments), request.percent),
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


_SWITCHES = "source_parts"
PARTS = PartStatus(
    query=_switches_query,
    replies={_SWITCHES: _switches},
    combined={_SWITCHES: _switches},
    keep_one_on=True,
    remembers_appearance=True,
    put_back=(("white_kelvin", 3), ("white_level", 3), ("ripple_speed", 1)),
    lowest_section_level=1,
)
PARTS_WITH_EXCHANGE = replace(PARTS, exchange_ends=True)

_RESTORE_ORDER = (3, 1, 2)  # the bottom before the top and side
WHOLE_FADES = SourceCommands(partial(fade, sections=False), {"1:single:1": "whole", "1:1:1": "side"}, _RESTORE_ORDER)
SECTION_FADES = SourceCommands(partial(fade, sections=True), {"3:0:2": "top", "3:1:2": "side"}, _RESTORE_ORDER)
