"""Groups of bulbs that each play their own effect."""

from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

from ...protocol.converters import segment_mask_lsb
from ...protocol.frame import child, parse_exact, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import resolve_palette
from ..editing import Editor, EffectError, integer, rgb
from .drawing import DRAWING
from .effects import PALETTE
from .palette import ChromaticFamily

_WIRE = schema_root("h7046")
_PALETTE = resolve_palette(PALETTE)
_BULBS = 10
_MASK_SIZE = 2
_HEADER = 3  # reserved, group count and mask size
_GROUP_HEADER = _MASK_SIZE + 5  # mode and effect length
_CODE_MAX = 0xFF
_SPEED_MAX = 100
# Where a drawn look starts: its one or three colours, top first, what lies behind them, and how a still one moves.
_STARTS = {
    "colours": [[255, 159, 10], [255, 69, 58], [94, 92, 230]],
    "background": [0, 0, 0],
    "still": {"speed": 0, "action": 0},
}


def grouped_body(assignments: Sequence[tuple[Sequence[int], bytes]]) -> bytes:
    """Later edits replace earlier selections; equal effects share one mask."""
    bulbs: dict[int, bytes] = {}
    for selection, effect in assignments:
        segment_mask_lsb(selection, _BULBS)
        bulbs.update(dict.fromkeys(selection, effect))
    groups: dict[bytes, list[int]] = {}
    for bulb in sorted(bulbs):
        groups.setdefault(bulbs[bulb], []).append(bulb)
    root = _WIRE.GroupedEffectBody()
    root.num_groups, root.mask_size = len(groups), _MASK_SIZE
    root.groups = []
    for effect, selected in groups.items():
        group = child(_WIRE.Group, root)
        group.mask = segment_mask_lsb(selected, _BULBS).to_bytes(_MASK_SIZE, "little")
        group.len_effect, group.effect = len(effect), effect
        root.groups.append(group)
    return serialize(root, _HEADER + sum(_GROUP_HEADER + len(effect) for effect in groups))


def rewrite_scene(body: bytes) -> bytes:
    """A scene's groups as the editor writes them: identical effects share one mask."""
    assignments = []
    for group in parse_exact(_WIRE.GroupedCatalogue, body).groups:
        mask = int.from_bytes(group.mask, "little")
        assignments.append(([bulb + 1 for bulb in range(mask.bit_length()) if mask >> bulb & 1], group.effect))
    return grouped_body(assignments)


def _palette_body(content: Mapping[str, Any]) -> bytes:
    code, substyle = integer(content, "family", 0, _CODE_MAX), integer(content, "style", 0, _CODE_MAX)
    family = next((item for item in _PALETTE.families if item.code == code), None)
    if not isinstance(family, ChromaticFamily) or substyle not in {style.code for style in family.substyles}:
        raise EffectError(f"effect {code}/{substyle} is not in the catalogue")
    if not family.grouped:
        raise EffectError(f"{family.label} cannot be used in bulb groups")
    colours = content.get("palette")
    low, high = _PALETTE.colour_bounds(((code, substyle),))
    if not isinstance(colours, Sequence) or not low <= len(colours) <= high:
        raise EffectError(f"palette must contain {low} to {high} colours")
    speed = integer(content, "speed", family.speed_min, _SPEED_MAX)
    return family.body(substyle, speed, tuple(rgb(colour, "palette colour") for colour in colours), content)


def _drawing_body(content: Mapping[str, Any]) -> bytes:
    body = DRAWING.encode(content)
    assert isinstance(body, bytes)
    return body


type _Effects = Mapping[str, Callable[[Mapping[str, Any]], bytes]]


def _encode(content: Mapping[str, Any], *, effects: _Effects) -> bytes:
    groups = content.get("groups")
    if not isinstance(groups, list) or not groups:
        raise EffectError("select at least one bulb group")
    assignments = []
    for group in groups:
        if not isinstance(group, Mapping) or not isinstance(group.get("bulbs"), list):
            raise EffectError("expected a bulb selection")
        effect = group.get("child")
        if not isinstance(effect, Mapping) or (body := effects.get(str(effect.get("kind")))) is None:
            raise EffectError(f"expected a {' or '.join(effects)} for the selected bulbs")
        assignments.append((group["bulbs"], body(effect)))
    try:
        return grouped_body(assignments)
    except ValueError as err:
        raise EffectError(str(err)) from err


def _groups(effects: _Effects, **studio: Any) -> Editor:
    catalogue = {"grouped_positions": _BULBS, **studio}
    return Editor(lambda: catalogue, partial(_encode, effects=effects), Subtype.grouped_effect)


PALETTE_GROUPS = _groups({"palette": _palette_body})
DRAWING_GROUPS = _groups(
    {"palette": _palette_body, "drawing": _drawing_body}, grouped_starts=_STARTS, grouped_canvas=True
)
