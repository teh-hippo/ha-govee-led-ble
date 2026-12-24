"""Whole-device colour, through the standard writer's arguments."""

from .. import load_generated_class
from ..converters import KELVIN_STEP, KelvinRange, Rgb, shown_rgb
from ..frame import child, rgb_node, serialize_frame

Whole = load_generated_class("whole_colour", "WholeColour")
_WARM_WHITE = KelvinRange(2700, 6500)
_BOUNDED_PICKER = KelvinRange(2700, 6500, palette_aliases=True)
_PICKER_KELVIN = {
    rgb: value
    for index, alias in enumerate(
        (
            "ffa957 ffad5e ffb165 ffb46b ffb872 ffbb78 ffbe7e ffc184 ffc489 ffc78f "
            "ffc994 ffcc99 ffce9f ffd1a3 ffd3a8 ffd5ad ffd7b1 ffd9b6 ffdbba ffddbe "
            "ffdfc2 ffe1c6 ffe3ca ffe4ce ffe6d2 ffe8d5 ffe9d9 ffebdc ffece0 ffeee3 "
            "ffefe6 fff0e9 fff2ec fff3ef fff4f2 fff5f5 fff6f8 fff8fb fff9fd"
        ).split()
    )
    for value, canonical in (_WARM_WHITE(_WARM_WHITE.low + index * KELVIN_STEP),)
    for rgb in (canonical, tuple(bytes.fromhex(alias)))
}


def picker_kelvin(rgb: Rgb) -> int | None:
    return _PICKER_KELVIN.get(rgb)


def bounded_picker_kelvin(rgb: Rgb) -> int | None:
    return _BOUNDED_PICKER.kelvin_of(rgb)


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


def picker_static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    """Keep the picked RGB; an exact white-palette match also carries its temperature and canonical colour."""
    if not kelvin and (value := picker_kelvin(rgb_direct)) is not None:
        kelvin, preview = _WARM_WHITE(value)
    return static_colour(rgb_direct, kelvin, preview, mask)


def bounded_picker_static_colour(rgb_direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    if not kelvin and (value := bounded_picker_kelvin(rgb_direct)) is not None:
        kelvin, preview = _WARM_WHITE(value)
    return static_colour(rgb_direct, kelvin, preview, mask)
