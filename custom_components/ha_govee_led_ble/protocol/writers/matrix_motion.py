"""Single matrix motion body for a native upload."""

from .. import load_generated_class
from ..converters import Rgb
from ..frame import rgb_node, serialize

Wire = load_generated_class("matrix_motion", "MatrixMotion")


def encode(
    motion: str,
    speed: int,
    palette: tuple[Rgb, ...],
    *,
    direction: str | None = None,
    shape: str | None = None,
    width: int | None = None,
    count: int | None = None,
    cube: int | None = None,
    trail: bool | None = None,
    background: Rgb | None = None,
) -> bytes:
    root = Wire()
    root.motion = Wire.Effect[motion]
    root.speed = speed
    root.direction = Wire.Movement[direction or "diffuse"] if root.has_direction else None
    root.shape = Wire.Outline[shape] if shape else None
    root.width, root.count, root.cube = width, count, cube
    root.trail = int(trail) if trail is not None else None
    root.background = rgb_node(root, background) if background else None
    root.reserved = Wire.fixed_reserved
    root.ball_setting = Wire.fixed_ball_setting
    root.ripple_settings = Wire.fixed_ripple_settings
    root.mode = Wire.fixed_mode
    root.kaleidoscope_mode = Wire.fixed_kaleidoscope_mode
    root.num_colours = len(palette)
    root.colours = [rgb_node(root, colour) for colour in palette]
    root.len_body = root.body_size
    return serialize(root, root.encoded_size)
