"""Native effects on the matrix."""

from ...protocol.frame import parse_exact, schema_root, serialize
from ..effects import WAIT_AS_SCENES
from ..vocab import NATIVE_BODY_SUBTYPE, EffectKind, NativeEffects, NativeFamily, SceneDirections, Transfer
from .recolour import GROUPED_PICTURES, MATRIX_ANIMATION


def _number_layers(body: bytes) -> bytes:
    """A painted scene's layers, numbered in the order each group holds them."""
    drawing = parse_exact(schema_root("h6020").RasterDrawing, body)
    graffiti = drawing.effect.body
    for group in (graffiti.top, graffiti.middle, graffiti.bottom):
        for number, layer in enumerate(group.layers, 1):
            layer.record.ordinal = number
    return serialize(drawing, len(body))


LARGE_PACKET_GAP = 0.015  # seconds before each write of a large-packet upload


def _sprite_speed(body: bytes, speed: int) -> bytes:
    scene = parse_exact(schema_root("h6020").SpriteScene, body)
    scene.speed = speed
    return serialize(scene, len(body))


def _sprite_direction(body: bytes) -> int:
    return int(parse_exact(schema_root("h6020").SpriteScene, body).direction)


def _turn_sprite(body: bytes, direction: int) -> bytes:
    scene = parse_exact(schema_root("h6020").SpriteScene, body)
    scene.direction = direction
    return serialize(scene, len(body))


def _painted_speeds(body: bytes, option: tuple[int, int, tuple[tuple[int, int, int], ...]]) -> bytes:
    """Each layer that follows the scene keeps its proportion of the chosen speed, to the nearest whole byte."""
    speed, default, layers = option
    drawing = parse_exact(schema_root("h6020").RasterDrawing, body)
    graffiti = drawing.effect.body
    groups = (graffiti.top, graffiti.middle, graffiti.bottom)
    for group, layer, value in layers:
        groups[group].layers[layer].record.speed = (2 * speed * value + default) // (2 * default) % 256
    return serialize(drawing, len(body))


_Movement = schema_root("h6020").Movement
_SPRITE_DIRECTIONS = SceneDirections(
    _sprite_direction,
    _turn_sprite,
    {
        _Movement.up: "Up",
        _Movement.down: "Down",
        _Movement.diffuse: "Diffuse",
        _Movement.gather: "Gather",
        _Movement.clockwise: "Clockwise",
        _Movement.anticlockwise: "Counterclockwise",
    },
)

_FAMILIES = {
    764: NativeFamily(
        EffectKind.NATIVE_DIY,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=_sprite_speed,
        directions=_SPRITE_DIRECTIONS,
        marked=False,
        before_write_interval=WAIT_AS_SCENES,
        recolour=MATRIX_ANIMATION,
    ),
    770: NativeFamily(
        EffectKind.NATIVE_PAINT,
        Transfer.WORD_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=_painted_speeds,
        rewrite_scene=_number_layers,
        before_write_interval=LARGE_PACKET_GAP,
        marked=False,
        recolour=GROUPED_PICTURES,
    ),
}

NATIVE = NativeEffects(_FAMILIES, start=None, first_section=None, second_section=None)
