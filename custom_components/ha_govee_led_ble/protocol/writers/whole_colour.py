"""Whole-device colour, through the standard writer's arguments."""

from .. import load_generated_class
from ..converters import WHITE_SWATCHES, KelvinRange, Rgb, shown_rgb
from ..frame import child, rgb_node, serialize_frame

Whole = load_generated_class("whole_colour", "WholeColour")


def static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    if mask != 1:
        raise ValueError("whole-device colour cannot select segments")
    root = Whole()
    root.body = child(Whole.Colour, root)
    root.body.rgb_direct = rgb_node(root.body, rgb_direct)
    root.body.kelvin = kelvin
    root.body.rgb_preview = rgb_node(root.body, preview)
    return serialize_frame(root)


def companion_static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """A Kelvin write that also carries its companion RGB in the direct field."""
    return static_colour(shown_rgb(rgb_direct, kelvin, preview), kelvin, preview, mask)


def picker_static_colour(
    rgb_direct: Rgb,
    kelvin: int,
    preview: Rgb,
    mask: int,
    *,
    swatches: KelvinRange = WHITE_SWATCHES,
    white_rgb_in_both_fields: bool = False,
) -> bytes:
    """Keep the picked RGB; an exact white-palette match also carries its temperature and canonical colour."""
    if kelvin and white_rgb_in_both_fields:
        return companion_static_colour(rgb_direct, kelvin, preview, mask)
    if not kelvin and (value := swatches.kelvin_of(rgb_direct)) is not None:
        kelvin, preview = swatches(value)
    return static_colour(rgb_direct, kelvin, preview, mask)
