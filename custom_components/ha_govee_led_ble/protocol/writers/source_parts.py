"""Separate writes for the side mask, top position and independent white source."""

from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import child, rgb_node, serialize, serialize_frame
from ..transport import fragment_byte_indexed
from .effect_bodies import Subtype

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
