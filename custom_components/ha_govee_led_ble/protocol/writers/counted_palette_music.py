"""Write counted-palette music bodies and selectors."""

from collections.abc import Mapping, Sequence
from typing import Any

from .. import load_generated_class
from ..converters import Rgb
from ..frame import SharedValues, child, rgb_node, serialize, serialize_frame
from ..transport import fragment_byte_indexed
from .effect_bodies import Subtype

CountedPaletteMusic = load_generated_class("counted_palette_music", "CountedPaletteMusic")
CountedPaletteMusicSelector = load_generated_class("counted_palette_music_selector", "CountedPaletteMusicSelector")
BulbMusic = load_generated_class("bulb_music", "BulbMusic")
ChromaticMusic = load_generated_class("chromatic_music", "ChromaticMusic")

_RGB_SIZE: int = SharedValues().rgb_size
_BYTE_MAX = 0xFF


def _mist_origin(settings: Mapping[str, int | str | Rgb]) -> dict[str, int]:
    if settings.keys() != {"position"}:
        raise ValueError("floating mist requires a position")
    position = CountedPaletteMusic.MistPosition(settings["position"])
    columns = CountedPaletteMusic.MistColumn
    rows = CountedPaletteMusic.MistRow
    if position is CountedPaletteMusic.MistPosition.random:
        return {"column": columns.random, "row": rows.random}
    row_choices = (rows.top, rows.middle, rows.bottom)
    column, row = divmod(position, len(row_choices))
    return {"column": (columns.left, columns.centre, columns.right)[column], "row": row_choices[row]}


def dual_body(code: int, parts: Mapping[str, tuple[int, Sequence[Rgb], Mapping[str, int | Rgb]]]) -> list[bytes]:
    family: Any = type(code)
    if parts.keys() != set(family.targets):
        raise ValueError("invalid paired music targets")
    root = family.pair()
    root.mode, root.padding = code, []
    size = 1
    for target in family.targets:
        mode, palette, settings = parts[target]
        part = child(family.part, root)
        part.mode = mode
        part.body = child(family.body, part, mode, True)
        part.len_body = _fill(part.body, mode, palette, settings)
        setattr(root, target, part)
        size += 2 + part.len_body
    return fragment_byte_indexed(Subtype.music_body, serialize(root, size))


def _tail(parent: Any, code: int, settings: Mapping[str, int | str | Rgb]) -> tuple[Any, int]:
    schema = getattr(type(code), "body", None)
    if schema is None or code not in schema.layouts:
        raise ValueError(f"no music layout for {code!r}")
    record, fields, size = schema.layouts[code]
    if record is CountedPaletteMusic.MistOrigin:
        settings = _mist_origin(settings)
    if settings.keys() != fields.keys():
        raise ValueError(f"{code!r} requires music parameters: {', '.join(sorted(fields)) or 'none'}")
    tail = child(record, parent)
    for name, kind in fields.items():
        if kind is tuple:
            colour = settings[name]
            if (
                not isinstance(colour, tuple)
                or len(colour) != _RGB_SIZE
                or any(not 0 <= c <= _BYTE_MAX for c in colour)
            ):
                raise ValueError(f"music parameter {name} must be an RGB colour")
            setattr(tail, name, rgb_node(tail, colour))
        else:
            value = settings[name]
            if not isinstance(value, int) or not 0 <= value <= _BYTE_MAX:
                raise ValueError(f"music parameter {name} must be an integer fitting one byte")
            setattr(tail, name, kind(value))
    return tail, size


def _fill(body: Any, code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> int:
    body.num_palette = len(palette)
    body.palette = [rgb_node(body, colour) for colour in palette]
    body.tail, length = _tail(body, code, settings)
    body.padding = []
    return 1 + _RGB_SIZE * len(palette) + length


def music_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    schema = getattr(type(code), "body", None)
    if schema is None:
        raise ValueError(f"no music layout for {code!r}")
    single = getattr(type(code), "single", None)
    root = (single or schema)()
    root.mode = code
    if single:
        root.body = child(schema, root, code, False)
    size = 1
    if code is ChromaticMusic.ModeCode.rhythm:
        options = dict(settings)
        root.soft = options.pop("soft")
        settings = options
        size += 1
    size += _fill(root.body if single else root, code, palette, settings)
    return fragment_byte_indexed(Subtype.music_body, serialize(root, size))


def bar_selector(code: int, sensitivity: int, settings: Mapping[str, int | str | Rgb]) -> bytes:
    root = CountedPaletteMusicSelector.Bar()
    body = root.body = child(CountedPaletteMusicSelector.BarBody, root)
    body.sensitivity = sensitivity
    body.mode_id = code
    body.style = CountedPaletteMusic.MusicStyle(settings.get("style", CountedPaletteMusic.MusicStyle.dynamic))
    body.heavy_bass = settings["heavy_bass"]
    return serialize_frame(root)


def selector(code: int, sensitivity: int) -> bytes:
    """Write a counted-palette music selector with raw mode and sensitivity bytes."""
    root = CountedPaletteMusicSelector()
    root.mode = code
    root.sensitivity = sensitivity
    return serialize_frame(root)
