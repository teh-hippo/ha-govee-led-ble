"""Fades and combined scenes across the lamp's separate light sources."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import child, parse_child, parse_exact, rgb_node, schema_root, serialize
from ...protocol.transport import Upload
from ...protocol.writers.effect_bodies import EffectBodies, SpeedPage, Subtype, apply_speed, layered_scene
from ..catalogue import SceneOperation, scenes
from ..editing import Editor, EffectError, integer, rgb
from ..scenes import SceneRoute

_WIRE = schema_root("h60b0")
_MAX_COLOURS = 8
_FAMILY = _WIRE.SideFamily
_BASIC = {
    "fade": 1,
    "breathe": 2,
    "twinkle": 3,
    "rainbow": 4,
    "graffiti": 5,
    "flow": 6,
    "alternate": 7,
    "gleam": 8,
    "cover": 9,
    "colourful": 10,
}
_SINGLE_COLOUR = frozenset({"graffiti", "gleam", "diffuse", "top_jump"})
_RANGES = {"breathe": (0, 100), "twinkle": (15, 100)}
_SETTINGS = {"flow": 1, "cover": 1, "diffuse": 3, "meteor": 0}
_DIRECTIONS = {"clockwise": 1, "anticlockwise": 2}
_TOP_DIRECTIONS = {**_DIRECTIONS, "turn_back": 3}
_TOP = ("top_fade", "top_breathe", "top_rainbow", "top_twinkle", "top_jump")


def _palette(parent: Any, speed: int, colours: tuple[Rgb, ...]) -> Any:
    palette = child(_WIRE.Palette, parent)
    palette.speed, palette.num_colours = speed, len(colours)
    palette.colours = [rgb_node(palette, colour) for colour in colours]
    return palette


def _basic(root: Any, part: _Part) -> int:
    effect, colours = part.target, part.colours
    root.layout = _BASIC[effect]
    basic = root.body = child(_WIRE.Basic, root)
    basic.direction = part.direction if effect == "cover" else 0
    basic.speed, basic.num_colours = part.speed, len(colours)
    if effect == "gleam":
        basic.num_background, basic.background = b"\x01", rgb_node(basic, part.background)
    basic.colours = [rgb_node(basic, colour) for colour in colours]
    return 4 + 3 * len(colours) + (4 if effect == "gleam" else 0)


@dataclass(frozen=True)
class _Part:
    target: str
    speed: int
    colours: tuple[Rgb, ...]
    direction: int = 1
    background: Rgb = (1, 1, 1)
    flow: int = 50
    colourful: bool = False


def _side_effect(zone: Any, part: _Part) -> int:
    effect = part.target
    zone.family = _FAMILY[effect]
    body = zone.effect = child(_WIRE.SideEffect, zone)
    body.speed, body.num_colours = part.speed, len(part.colours)
    body.colours = [rgb_node(body, colour) for colour in part.colours]
    size = 2 + 3 * len(part.colours)
    if effect in _RANGES:
        body.low, body.high = _RANGES[effect]
        size += 2
    if effect in _SETTINGS:
        settings = {**_SETTINGS, "cover": part.direction, "meteor": int(part.colourful)}
        body.setting = settings[effect]
        size += 1
    if effect == "gleam":
        body.background, body.background_flag = rgb_node(body, part.background), 0
        size += 4
    return size


def _top_effect(top: Any, part: _Part) -> int:
    family = part.target.removeprefix("top_")
    top.family = _WIRE.TopFamily[family]
    body = top.effect = child(_WIRE.TopEffect, top)
    body.speed, body.num_colours = part.speed, len(part.colours)
    body.colours = [rgb_node(body, colour) for colour in part.colours]
    if family in _RANGES:
        body.low, body.high = _RANGES[family]
        return 8 + 3 * len(part.colours)
    return 6 + 3 * len(part.colours)


def _sections(root: Any, top: _Part | None, side: _Part | None) -> int:
    body = root.body = child(_WIRE.Sections, root)
    body.top = child(_WIRE.Ripple, body)
    body.side = child(_WIRE.SideZone, body)
    if top is None:
        assert side is not None
        body.top.flow_speed, body.top.direction, body.top.enabled = side.speed, 1, 0
        body.len_top = 3
    else:
        body.top.flow_speed, body.top.direction, body.top.enabled = top.flow, top.direction, 1
        body.len_top = _top_effect(body.top, top)
    if side is None:
        body.side.family = _FAMILY.dark
        body.len_side = 1
    else:
        body.len_side = 1 + _side_effect(body.side, side)
    layout: int = body.len_top + body.len_side + 4
    root.layout = layout
    return layout + 2


def _whole(root: Any, part: _Part) -> int:
    root.layout = 13
    body = root.body = child(_WIRE.Advanced, root)
    size = 3 + 3 * len(part.colours)
    body.len_side = size
    whole = body.side = child(_WIRE.Whole, body)
    whole.fade = _palette(whole, part.speed, part.colours)
    return 5 + size


def _body(fill: Callable[[Any], int]) -> bytes:
    root = _WIRE.SourceFadeBody()
    root.padding = []
    return serialize(root, fill(root))


def _ripple(param: bytes, pages: Sequence[SpeedPage], option: int | None) -> bytes:
    source = parse_exact(EffectBodies.RippleCatalogue, param)
    upload = _WIRE.RippleUpload()
    upload.len_side, upload.len_top = len(source.side._raw_body), source.len_top
    upload.side = parse_child(_WIRE.LayeredEffect, upload, source.side._raw_body)
    upload.top = parse_child(_WIRE.RippleSection, upload, source.top)
    upload.padding = []
    if option is not None:
        apply_speed([record.body for record in upload.side.records], pages, option)
        for page in pages:
            if 0 <= page.page < len(upload.top.records):
                ripple = upload.top.records[page.page].body
                if option < len(page.ripple_move):
                    ripple.movement_speed = page.ripple_move[option]
                if option < len(page.ripple_colour):
                    ripple.colour_speed = page.ripple_colour[option]
    return serialize(upload, 4 + upload.len_side + upload.len_top)


def _is_ripple(param: bytes) -> bool:
    return param.startswith(EffectBodies.RippleCatalogue.marker)


def _scene(param: bytes, pages: Sequence[SpeedPage], option: int | None) -> Upload:
    if _is_ripple(param):
        return Upload(Subtype.ripple_scene, _ripple(param, pages, option))
    return layered_scene(param, pages, option, compose=True)


SCENES = SceneRoute(operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}), compose=_scene)


def _encode_ripple(content: Mapping[str, Any]) -> bytes:
    scene = scenes("h60b0").get(str(content.get("target")))
    if scene is None or not _is_ripple(scene.param):
        raise EffectError("a ripple effect requires a combined scene")
    speed = content.get("speed")
    if speed is not None and not scene.accepts_speed(speed):
        raise EffectError("unsupported ripple speed index")
    return _ripple(scene.param, scene.speed_pages, speed)


def _part(content: Mapping[str, Any], targets: Mapping[str, str], *, colourful: bool = False) -> _Part:
    target = content.get("target")
    if not isinstance(target, str) or target not in targets:
        raise EffectError("unsupported source fade target")
    palette = content.get("palette")
    least = _least(target)
    if not isinstance(palette, list) or not least <= len(palette) <= _MAX_COLOURS:
        raise EffectError(f"{targets[target]} needs {least} to {_MAX_COLOURS} colours")
    directions = _TOP_DIRECTIONS if target in _TOP else _DIRECTIONS
    direction = content.get("direction", "clockwise")
    if not isinstance(direction, str) or direction not in directions:
        raise EffectError(f"direction must be one of {', '.join(directions)}")
    switch = content.get("colourful", False)
    if not isinstance(switch, bool) or (switch and not (colourful and target == "meteor")):
        raise EffectError("only a combined side meteor can be colourful")
    return _Part(
        target,
        integer(content, "speed", 1, PERCENT_MAX),
        tuple(rgb(item, "fade colour") for item in palette),
        directions[direction],
        rgb(content["background"], "background colour") if "background" in content else (1, 1, 1),
        integer(content, "flow_rate", 0, PERCENT_MAX) if target in _TOP else 50,
        switch,
    )


def _encode_fade(content: Mapping[str, Any], targets: Mapping[str, str]) -> bytes:
    part = _part(content, targets)
    if part.target == "side":
        return _body(partial(_whole, part=part))
    return _body(partial(_basic, part=part))


def _encode_section(content: Mapping[str, Any], targets: Mapping[str, str]) -> bytes:
    main = _part(content, targets)
    if "side" not in content:
        top = main if main.target in _TOP else None
        return _body(partial(_sections, top=top, side=None if top else main))
    if main.target not in _TOP or not isinstance(content["side"], Mapping):
        raise EffectError("only a top effect can carry a side effect")
    side = _part(content["side"], _SIDE_TARGETS, colourful=True)
    return _body(partial(_sections, top=main, side=side))


def _least(target: str) -> int:
    return 1 if target in _SINGLE_COLOUR else 2


def _directions(target: str) -> tuple[str, ...]:
    if target in _TOP:
        return tuple(_TOP_DIRECTIONS)
    return tuple(_DIRECTIONS) if target == "cover" else ()


def _template(kind: str, target: str) -> dict[str, Any]:
    template: dict[str, Any] = {"kind": kind, "target": target, "speed": 50, "palette": [[255, 0, 0], [0, 0, 255]]}
    if _directions(target):
        template["direction"] = "clockwise"
    if target in _TOP:
        template["flow_rate"] = 50
    if target == "gleam":
        template["background"] = [1, 1, 1]
    return template


def _combined(target: str) -> dict[str, Any]:
    side = _template("section_fade", "fade")
    del side["kind"]
    return {**_template("section_fade", target), "side": side}


def _item(template: str, label: str, target: str) -> dict[str, Any]:
    item: dict[str, Any] = {"id": template, "label": label, "target": target, "palette_min": _least(target)}
    if _directions(target):
        item["directions"] = list(_directions(target))
    if target == "gleam":
        item["background"] = [1, 1, 1]
    if target == "meteor":
        item["colourful"] = True
    if target in _TOP:
        item["companions"] = list(_SIDE_TARGETS)
    return item


def _fades(
    kind: str, targets: Mapping[str, str], encode: Callable[..., bytes], combined: Mapping[str, str] | None = None
) -> Editor:
    ids = {target: f"template:h60b0:{kind}:{target}" for target in targets}
    pairs = {target: f"template:h60b0:{kind}:{target}_with_side" for target in combined or {}}
    return Editor(
        lambda: {
            "fades": [
                *(_item(ids[target], label, target) for target, label in targets.items()),
                *(_item(pairs[target], label, target) for target, label in (combined or {}).items()),
            ]
        },
        partial(encode, targets=targets),
        templates={
            **{ids[target]: _template(kind, target) for target in targets},
            **{pairs[target]: _combined(target) for target in pairs},
        },
    )


_NAMES = {
    "fade": "Fade",
    "breathe": "Breathe",
    "twinkle": "Twinkle",
    "rainbow": "Rainbow",
    "graffiti": "Graffiti",
    "flow": "Flow",
    "alternate": "Alternate",
    "gleam": "Gleam",
    "cover": "Cover",
    "colourful": "Colourful",
    "diffuse": "Diffuse",
    "meteor": "Meteor",
}
_SIDE_TARGETS = {key: f"Side {_NAMES[key].lower()}" for key in (*_BASIC, "diffuse", "meteor")}
_TOP_TARGETS = {key: f"Top {key.removeprefix('top_')}" for key in _TOP}
SOURCE_FADES = _fades("source_fade", {**{key: _NAMES[key] for key in _BASIC}, "side": "Side fade"}, _encode_fade)
SECTION_FADES = _fades(
    "section_fade",
    {**_SIDE_TARGETS, **_TOP_TARGETS},
    _encode_section,
    {key: f"{label} and side" for key, label in _TOP_TARGETS.items()},
)
RIPPLE = Editor(
    dict,
    _encode_ripple,
    Subtype.ripple_scene,
    {"template:h60b0:combined": {"kind": "ripple_compose", "target": "dracarys"}},
)
