"""Fades and combined scenes across the lamp's separate light sources."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import child, parse_child, parse_exact, rgb_node, schema_root, serialize
from ...protocol.transport import Transfer, Upload
from ...protocol.writers.effect_bodies import EffectBodies, SpeedPage, Subtype, apply_speed, layered_scene
from ..catalogue import SceneOperation, SceneType
from ..editing import Editor, EffectError, integer, rgb
from ..scenes import SceneColours, SceneRoute
from .music import MUSIC_PALETTE
from .recolour import RIPPLE_SCENE

_WIRE = schema_root("h60b0")
_MAX_COLOURS = 8
_SLOWEST = 1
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
_RANGES = {"breathe": (0, 100), "twinkle": (15, 100)}
_SETTINGS = {"flow": 1, "cover": 1, "diffuse": 3, "meteor": 0}
_DIRECTIONS = {"clockwise": 1, "anticlockwise": 2}
_TOP_DIRECTIONS = {**_DIRECTIONS, "turn_back": 3}
_TOP = ("top_fade", "top_breathe", "top_rainbow", "top_twinkle", "top_jump")
_ADVANCED_TOP = _WIRE.AdvancedTop


def _fill_basic(basic: Any, part: _Part, layout: int) -> int:
    colours = part.colours
    basic.direction = part.direction if layout == _BASIC["cover"] else 0
    basic.speed, basic.num_colours = part.speed, len(colours)
    if layout == _BASIC["gleam"]:
        basic.num_background, basic.background = b"\x01", rgb_node(basic, part.background)
    basic.colours = [rgb_node(basic, colour) for colour in colours]
    return 3 + 3 * len(colours) + (4 if layout == _BASIC["gleam"] else 0)


def _basic(root: Any, part: _Part) -> int:
    root.layout = _BASIC[part.target]
    root.body = child(_WIRE.Basic, root, root.layout)
    return 1 + _fill_basic(root.body, part, root.layout)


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
    if top is None and side is not None and side.colourful:
        body.top.flow_speed, body.top.direction, body.top.enabled = 50, 1, 1
        body.top.family = _WIRE.TopFamily.none
        body.len_top = 4
    elif top is None:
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


def _advanced(root: Any, top: _Part | None, side: _Part | None) -> int:
    root.layout = 13
    body = root.body = child(_WIRE.Advanced, root)
    body.top_family = _ADVANCED_TOP[top.target.removeprefix("top_")] if top else _ADVANCED_TOP.none
    body.side_family = _BASIC[side.target.removeprefix("side_")] if side else 0
    body.len_top = body.len_side = 0
    if top is not None:
        effect = body.top = child(_WIRE.AdvancedTopEffect, body, body.top_family)
        effect.speed, effect.num_colours = top.speed, len(top.colours)
        effect.colours = [rgb_node(effect, colour) for colour in top.colours]
        effect.direction, effect.flow_speed = top.direction, top.flow
        body.len_top = 5 + 3 * len(top.colours)
    if side is not None:
        body.side = child(_WIRE.Basic, body, body.side_family)
        body.len_side = _fill_basic(body.side, side, body.side_family)
    size: int = 5 + body.len_top + body.len_side
    return size


def _body(fill: Callable[[Any], int]) -> bytes:
    root = _WIRE.SourceFadeBody()
    root.padding = []
    return serialize(root, fill(root))


def _ripple(
    param: bytes, pages: Sequence[SpeedPage], option: int | None, ripple_page: Callable[[int, int], int]
) -> bytes:
    source = parse_exact(EffectBodies.RippleCatalogue, param)
    upload = _WIRE.RippleUpload()
    upload.len_side, upload.len_top = len(source.side._raw_body), source.len_top
    upload.side = parse_child(_WIRE.LayeredEffect, upload, source.side._raw_body)
    upload.top = parse_child(_WIRE.RippleSection, upload, source.top)
    upload.padding = []
    if option is not None:
        apply_speed([record.body for record in upload.side.records], pages, option)
        for number, record in enumerate(upload.top.records):
            wanted = ripple_page(number, option)
            if page := next((page for page in pages if page.page == wanted), None):
                if option < len(page.ripple_move):
                    record.body.movement_speed = page.ripple_move[option]
                if option < len(page.ripple_colour):
                    record.body.colour_speed = page.ripple_colour[option]
    return serialize(upload, 4 + upload.len_side + upload.len_top)


def _is_ripple(param: bytes) -> bool:
    return param.startswith(EffectBodies.RippleCatalogue.marker)


def _composed(
    ripple_page: Callable[[int, int], int], param: bytes, pages: Sequence[SpeedPage], option: int | None
) -> Upload:
    if _is_ripple(param):
        return Upload(
            Subtype.ripple_scene,
            _ripple(param, pages, option, ripple_page),
            Transfer.BYTE_INDEX,
        )
    return layered_scene(param, pages, option, compose=True)


# Playing reads every ripple's speeds from the page numbered as the chosen speed; a preset keeps each ripple's own page.
_play_scene = partial(_composed, lambda _number, option: option)
stored_scene = partial(_composed, lambda number, _option: number)


def scene_route(before_write_interval: float) -> SceneRoute:
    return SceneRoute(
        scene_formats=frozenset(),
        uploads=True,
        selects_every_scene=False,
        palette_colours=None,
        confirm_start=False,
        upload_reply="status",
        operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}),
        compose=_play_scene,
        recolouring=SceneColours(
            offsets=range(0, 331, 30),
            start=0,
            by_type={SceneType.COMPOSE: RIPPLE_SCENE},
        ),
        before_write_interval=before_write_interval,
    )


@dataclass(frozen=True)
class _Kind:
    name: str
    targets: Mapping[str, str]
    companions: Mapping[str, str]
    single: frozenset[str]
    combined: Mapping[str, str]
    gleam_background: Rgb
    speeds: Mapping[str, int]  # where a template starts below or above the usual speed

    def least(self, target: str) -> int:
        return 1 if target in self.single else 2


def _base(target: str) -> str:
    return target.removeprefix("side_")


def _part(content: Mapping[str, Any], kind: _Kind, targets: Mapping[str, str], *, colourful: bool = False) -> _Part:
    target = content.get("target")
    if not isinstance(target, str) or target not in targets:
        raise EffectError("unsupported source fade target")
    palette = content.get("palette")
    least = kind.least(target)
    if not isinstance(palette, list) or not least <= len(palette) <= _MAX_COLOURS:
        raise EffectError(f"{targets[target]} needs {least} to {_MAX_COLOURS} colours")
    directions = _TOP_DIRECTIONS if target in _TOP else _DIRECTIONS
    direction = content.get("direction", "clockwise")
    if not isinstance(direction, str) or direction not in directions:
        raise EffectError(f"direction must be one of {', '.join(directions)}")
    switch = content.get("colourful", False)
    if not isinstance(switch, bool) or (switch and not (colourful and target == "meteor")):
        raise EffectError("only a section meteor can be colourful")
    return _Part(
        target,
        integer(content, "speed", _SLOWEST, PERCENT_MAX),
        tuple(rgb(item, "fade colour") for item in palette),
        directions[direction],
        rgb(content["background"], "background colour") if "background" in content else kind.gleam_background,
        integer(content, "flow_rate", 0, PERCENT_MAX) if target in _TOP else 50,
        switch,
    )


def _companion(content: Mapping[str, Any], kind: _Kind, main: _Part) -> _Part | None:
    if "side" not in content:
        return None
    if main.target not in _TOP or not isinstance(content["side"], Mapping):
        raise EffectError("only a top effect can carry a side effect")
    return _part(content["side"], kind, kind.companions, colourful=kind is _SECTION)


def _encode_fade(content: Mapping[str, Any]) -> bytes:
    main = _part(content, _SOURCE, _SOURCE.targets)
    side = _companion(content, _SOURCE, main)
    if main.target in _BASIC:
        return _body(partial(_basic, part=main))
    if main.target in _TOP:
        return _body(partial(_advanced, top=main, side=side))
    return _body(partial(_advanced, top=None, side=main))


def _encode_section(content: Mapping[str, Any]) -> bytes:
    main = _part(content, _SECTION, _SECTION.targets, colourful=True)
    side = _companion(content, _SECTION, main)
    if main.target in _TOP:
        return _body(partial(_sections, top=main, side=side))
    return _body(partial(_sections, top=None, side=main))


def _directions(target: str) -> tuple[str, ...]:
    if target in _TOP:
        return tuple(_TOP_DIRECTIONS)
    return tuple(_DIRECTIONS) if _base(target) == "cover" else ()


def _template(kind: _Kind, target: str) -> dict[str, Any]:
    template: dict[str, Any] = {
        "kind": kind.name,
        "target": target,
        "speed": kind.speeds.get(target, 50),
        "palette": [list(colour) for colour in MUSIC_PALETTE],
    }
    if _directions(target):
        template["direction"] = "clockwise"
    if target in _TOP:
        template["flow_rate"] = 50
    if _base(target) == "gleam":
        template["background"] = list(kind.gleam_background)
    if kind is _SECTION and target == "meteor":
        template["colourful"] = False
    return template


def _combined(kind: _Kind, target: str) -> dict[str, Any]:
    side = _template(kind, next(iter(kind.companions)))
    del side["kind"]
    return {**_template(kind, target), "side": side}


_DIRECTION_LABELS = {"clockwise": "Clockwise", "anticlockwise": "Counterclockwise", "turn_back": "Reverse"}


def _item(kind: _Kind, template: str, label: str, target: str) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": template,
        "label": label,
        "target": target,
        "palette": [kind.least(target), _MAX_COLOURS],
        "speed": [_SLOWEST, PERCENT_MAX],
        "speed_start": kind.speeds.get(target, 50),
        "flow_rate": [0, PERCENT_MAX],
        "flow_rate_label": "Flow rate",
    }
    if _directions(target):
        item["directions"] = list(_directions(target))
        item["direction_labels"] = {name: _DIRECTION_LABELS[name] for name in _directions(target)}
        item["direction_start"] = _directions(target)[0]
    if _base(target) == "gleam":
        item["background"] = list(kind.gleam_background)
    if kind is _SECTION and target == "meteor":
        item["colourful"] = True  # beside a top effect it starts colourful; on its own it does not
        item["colourful_label"] = "Colourful"
    if target in _TOP:
        item["companions"] = list(kind.companions)
    return item


def _fades(kind: _Kind, encode: Callable[[Mapping[str, Any]], bytes], *, start: str) -> Editor:
    ids = {target: f"template:h60b0:{kind.name}:{target}" for target in kind.targets}
    pairs = {target: f"template:h60b0:{kind.name}:{target}_with_side" for target in kind.combined}
    return Editor(
        lambda: {
            "fade_start": ids[start],
            "fades": [
                *(_item(kind, ids[target], label, target) for target, label in kind.targets.items()),
                *(_item(kind, pairs[target], label, target) for target, label in kind.combined.items()),
            ],
        },
        encode,
        templates={
            **{ids[target]: _template(kind, target) for target in kind.targets},
            **{pairs[target]: _combined(kind, target) for target in pairs},
        },
        subtype=Subtype.native_layers,
    )


_NAMES = {
    "fade": "Gradient",
    "breathe": "Breathe",
    "twinkle": "Twinkle",
    "rainbow": "Rainbow",
    "graffiti": "Graffiti",
    "flow": "Flow",
    "alternate": "Alternate",
    "gleam": "Gleam",
    "cover": "Cover",
    "colourful": "Colorful",
    "diffuse": "Diffuse",
    "meteor": "Meteor",
    "jump": "Jumping",
}
_SIDE_TARGETS = {key: f"Side {_NAMES[key].lower()}" for key in (*_BASIC, "diffuse", "meteor")}
_ADVANCED_SIDE = {f"side_{key}": f"Side {_NAMES[key].lower()}" for key in _BASIC}
_TOP_TARGETS = {key: f"Top {_NAMES[key.removeprefix('top_')].lower()}" for key in _TOP}
_PAIRS = {key: f"{label} and side" for key, label in _TOP_TARGETS.items()}
_SOURCE = _Kind(
    "source_fade",
    {**{key: _NAMES[key] for key in _BASIC}, **_ADVANCED_SIDE, **_TOP_TARGETS},
    _ADVANCED_SIDE,
    frozenset({"graffiti", "gleam", "side_graffiti", "side_gleam", "top_breathe", "top_twinkle", "top_jump"}),
    _PAIRS,
    gleam_background=(1, 1, 1),
    speeds={},
)
_SECTION = _Kind(
    "section_fade",
    {**_SIDE_TARGETS, **_TOP_TARGETS},
    _SIDE_TARGETS,
    frozenset({"top_jump"}),
    _PAIRS,
    gleam_background=(0, 0, 0),
    speeds={"meteor": 25},
)
SOURCE_FADES = _fades(_SOURCE, _encode_fade, start="fade")
SECTION_FADES = _fades(_SECTION, _encode_section, start="fade")
