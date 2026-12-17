"""One authored projection layer, without the saved scene marker."""

from dataclasses import dataclass
from typing import Any

from ..converters import Rgb
from ..frame import child, rgb_node, serialize
from .projector import Wire

PATTERNS = tuple(pattern.name for pattern in Wire.LightPattern)
DIRECTIONS = tuple(direction.name for direction in Wire.MovementDirection)


@dataclass(frozen=True)
class Aurora:
    enabled: bool
    brightness: int
    pattern: str
    speed: int
    colours: tuple[Rgb, ...]


@dataclass(frozen=True)
class Stars:
    enabled: bool
    brightness: int
    flicker: bool
    flicker_speed: int
    movement: bool
    movement_speed: int


def _source(layer: Any, source: Aurora) -> Any:
    node = child(Wire.Source, layer)
    node.enabled, node.brightness = int(source.enabled), source.brightness
    node.pattern = Wire.LightPattern[source.pattern]
    node.speed = source.speed
    palette = node.colours = child(Wire.Palette, node, False)
    palette.num_colours = len(source.colours)
    palette.colours = [rgb_node(palette, colour) for colour in source.colours]
    return node


def encode(speed: int, direction: str, stars: Stars, coarse: Aurora, fine: Aurora | None) -> bytes:
    scene = child(Wire.Scene, Wire())
    scene.num_layers = 1
    record = child(Wire.Record, scene)
    scene.layers = [record]
    layer = record.body = child(Wire.Layer, record)
    layer.movement, layer.direction = speed, Wire.MovementDirection[direction]
    layer.control = Wire.SourceSelection.unified if fine is None else Wire.SourceSelection.split
    layer.coarse = _source(layer, coarse)
    if fine is not None:
        layer.fine = _source(layer, fine)
    layer.stars, layer.brightness = int(stars.enabled), stars.brightness
    layer.flicker, layer.flicker_speed = int(stars.flicker), stars.flicker_speed
    layer.moving, layer.movement_speed = int(stars.movement), stars.movement_speed
    layer.duration, layer.tail = 0, b""
    record.len_body = layer.encoded_size
    return serialize(scene, scene.header_size + record.header_size + record.len_body)[1:]
