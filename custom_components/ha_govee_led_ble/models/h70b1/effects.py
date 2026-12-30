"""Advanced effects the curtain builds from its own settings."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..authoring import SAME_FAMILIES
from ..editing import EffectError, integer, rgb
from ..vocab import (
    OwnPaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .music import MUSIC_PALETTE

_WIRE = schema_root("h70b1")
_RGB_SIZE = 3
_HEAD_SIZE = 4  # effect length, effect and style
_PALETTE_HEAD = 1
_COLUMNS, _ROWS = 20, 26


@dataclass(frozen=True)
class _Setting:
    label: str
    default: int
    low: int
    high: int
    choices: tuple[str, ...] = ()  # labels for low to high
    wire: Callable[[int], dict[str, Any]] | None = None  # the fields a value writes, when not one of its own name
    when: tuple[str, int] | None = None  # the setting and value that show this one
    starts: tuple[str, tuple[tuple[int, int], ...]] | None = (
        None  # the setting whose value picks this one's start, and each start
    )
    palette_min: int = 1  # fewer colours come from the Basic page, which keeps this setting at its start

    def fields(self, name: str, value: int) -> dict[str, Any]:
        return {name: value} if self.wire is None else self.wire(value)

    def start(self, content: Mapping[str, Any], settings: Mapping[str, _Setting]) -> int:
        if self.starts is None:
            return self.default
        name, starts = self.starts
        return dict(starts)[_value(content, name, settings[name])]

    def studio(self, name: str, styles: list[int]) -> list[dict[str, Any]]:
        entry = {
            "name": name,
            "label": self.label,
            "min": self.low,
            "max": self.high,
            "default": self.default,
            "styles": styles,
            **({"options": list(self.choices)} if self.choices else {}),
            **({"when": _condition(self.when)} if self.when else {}),
            **({"palette_min": self.palette_min} if self.palette_min > 1 else {}),
        }
        if self.starts is None:
            return [entry]
        picker, starts = self.starts
        return [{**entry, "default": start, "when": _condition((picker, value))} for value, start in starts]


def _condition(when: tuple[str, int]) -> dict[str, Any]:
    return dict(zip(("setting", "value"), when, strict=True))


@dataclass
class _Colours:
    palette: tuple[Rgb, ...]  # written last; an effect can write it elsewhere and put other colours last
    secondary: tuple[Rgb, ...]


def _palette(parent: Any, colours: tuple[Rgb, ...]) -> Any:
    palette = child(_WIRE.CurtainPalette, parent)
    palette.num_colours = len(colours)
    palette.colours = [rgb_node(palette, colour) for colour in colours]
    return palette


@dataclass(frozen=True)
class _StyleFields:
    style: PaletteSubstyle
    options: str | None = None  # the field holding this style's own settings
    options_type: Any = None
    settings: Mapping[str, _Setting] = field(default_factory=dict)
    implied: Callable[[Any, Mapping[str, Any], _Colours, Mapping[str, _Setting]], int] | None = (
        None  # writes implied fields, sized
    )
    timed: bool = True
    secondary: bool = False  # takes the family's secondary colours


@dataclass(frozen=True, kw_only=True)
class _CurtainFamily(OwnPaletteFamily):
    body_type: Any
    style_type: Callable[[int], Any]
    style_fields: tuple[_StyleFields, ...] = ()
    secondary_when: tuple[str, int] | None = None  # the setting and value that show the secondary colours

    def __post_init__(self) -> None:
        object.__setattr__(self, "substyles", tuple(entry.style for entry in self.style_fields))
        super().__post_init__()

    @property
    def controls(self) -> frozenset[str]:  # type: ignore[override]
        return frozenset(name for entry in self.style_fields for name in entry.settings)

    def studio(self) -> dict[str, Any]:
        settings: dict[tuple[str, _Setting], list[int]] = {}
        for entry in self.style_fields:
            for name, spec in entry.settings.items():
                settings.setdefault((name, spec), []).append(entry.style.code)
        studio: dict[str, Any] = {
            "settings": [entry for (name, spec), codes in settings.items() for entry in spec.studio(name, codes)]
        }
        if secondary := [entry.style.code for entry in self.style_fields if entry.secondary]:
            studio["secondary_styles"] = secondary
            if self.secondary_when:
                studio["secondary_when"] = _condition(self.secondary_when)
        return studio if settings else {}

    def _secondary(self, chosen: _StyleFields, content: Mapping[str, Any]) -> tuple[Rgb, ...]:
        shown = chosen.secondary and self.secondary_bounds is not None
        if shown and self.secondary_when is not None:
            name, value = self.secondary_when
            shown = _value(content, name, chosen.settings[name]) == value
        if not shown or self.secondary_bounds is None:
            if "secondary" in content:
                raise EffectError(f"this {self.label} style has no secondary colours")
            return ()
        low, high = self.secondary_bounds
        colours = content.get(
            "secondary", [self.secondary_default] if isinstance(self.secondary_default, tuple) else []
        )
        if not isinstance(colours, list) or not low <= len(colours) <= high:
            raise EffectError(f"{chosen.style.label} requires {low} to {high} secondary colours")
        return tuple(rgb(colour, "secondary") for colour in colours)

    def body(self, style: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        chosen = next(entry for entry in self.style_fields if entry.style.code == style)
        if unsupported := sorted(name for name in self.controls & content.keys() if name not in chosen.settings):
            raise EffectError(f"this {self.label} style has no {', '.join(unsupported)}")
        if fixed := sorted(
            name for name in content.keys() & chosen.settings if len(palette) < chosen.settings[name].palette_min
        ):
            raise EffectError(f"{chosen.style.label} with {len(palette)} colour(s) has no {', '.join(fixed)}")
        colours = _Colours(palette, self._secondary(chosen, content))
        root = _WIRE.CurtainEffect()
        root.effect = _WIRE.CurtainEffectType(self.code)
        body = root.settings = child(self.body_type, root)
        body.style = self.style_type(style)
        written = 0
        if chosen.timed:
            body.speed = speed
            written += 1
        if chosen.options is not None:
            options = child(chosen.options_type, body)
            setattr(body, chosen.options, options)
            for name, spec in chosen.settings.items():
                for attribute, wire in spec.fields(
                    name, _value(content, name, spec, spec.start(content, chosen.settings))
                ).items():
                    setattr(options, attribute, wire)
                    written += 1
            if chosen.implied is not None:
                written += chosen.implied(options, content, colours, chosen.settings)
        body.palette = _palette(body, colours.palette)
        size = _HEAD_SIZE + written + _palette_size(colours.palette)
        root.len_effect = size - 2
        return serialize(root, size)


def _palette_size(colours: tuple[Rgb, ...]) -> int:
    return _PALETTE_HEAD + _RGB_SIZE * len(colours)


def _style(value: Any, label: str, palette_min: int) -> PaletteSubstyle:
    return PaletteSubstyle(int(value), value.name, label, palette_min)


@dataclass(frozen=True)
class _Enum:
    enum: Callable[[int], Any]
    name: str

    def __call__(self, value: int) -> dict[str, Any]:
        return {self.name: self.enum(value)}


@dataclass(frozen=True)
class _Pick:
    name: str
    values: tuple[Any, ...]

    def __call__(self, value: int) -> dict[str, Any]:
        return {self.name: self.values[value]}


def _unwritten(_value: int) -> dict[str, Any]:
    return {}


_UP_DOWN = ("Up", "Down")
_ON_OFF = ("Off", "On")
_TRAIL = ("None", "Weak", "Strong")
_COLOUR_CHOICES = ("Different color", "Same color")
_CENTRE_TITLE = "Mid-point Location"
_CENTRES = ("Upper left", "Upper right", "Center", "Bottom left", "Bottom right")
_CENTRE_POINTS = ((0, _ROWS - 1), (_COLUMNS - 1, _ROWS - 1), (_COLUMNS // 2, _ROWS // 2), (0, 0), (_COLUMNS - 1, 0))


_ADVANCED_SPIN_COLOURS = 2  # the Basic page takes one colour, with three portions round the centre


def _switch(label: str, default: int) -> _Setting:
    return _Setting(label, default, 0, 1, _ON_OFF)


def _same_colour(default: int) -> _Setting:
    return _Setting("Colour", default, 0, 1, _COLOUR_CHOICES)


def _gradient(default: int) -> _Setting:
    return _switch("Gradient Effect", default)


def _frequency(default: int) -> _Setting:
    return _Setting("Frequency", default, 1, 4)


def _portions(default: int) -> _Setting:
    return _Setting("Quantity of equal parts", default, 2, 10, palette_min=_ADVANCED_SPIN_COLOURS)


def _block_length(default: int, high: int) -> _Setting:
    return _Setting("Color Block Length", default, 1, high)


def _centre(value: int) -> dict[str, Any]:
    x, y = _CENTRE_POINTS[value]
    return {"centre_x": x, "centre_y": y}


_SMUDGE = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.smudge),
    key="smudge",
    label="Smudge",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Smudge,
    style_type=_WIRE.SmudgeStyle,
    style_fields=(
        _StyleFields(_style(_WIRE.SmudgeStyle.graffiti, "Graffiti", 1)),
        _StyleFields(
            _style(_WIRE.SmudgeStyle.cover, "Cover", 1),
            "cover",
            _WIRE.SmudgeCover,
            {
                "colourful": _switch("Colorful", 1),
                "direction": _Setting("Direction", 2, 1, 2, _UP_DOWN, _Enum(_WIRE.CoverDirection, "direction")),
            },
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.SmudgeStyle.graffiti),
    style_label="Style",
)


def _rhythm_area(
    start_x: int, block_length: int, start_y: int, end_y: int, frequency: int, same_colour: int
) -> dict[str, _Setting]:
    return {
        "start_x": _Setting("Abscissa of the Starting Point", start_x, 0, _COLUMNS),
        "block_length": _block_length(block_length, _ROWS - 6),
        "start_y": _Setting("Y-axis Range Start", start_y, 1, _ROWS),
        "end_y": _Setting("Y-axis Range End", end_y, 1, _ROWS),
        "frequency": _frequency(frequency),
        "same_colour": _same_colour(same_colour),
    }


_UNIFIED = int(_WIRE.RhythmGrouping.unified)
_INDIVIDUAL = int(_WIRE.RhythmGrouping.individual)


def _by_grouping(unified: _Setting, first_group: _Setting) -> _Setting:
    if unified.default == first_group.default:
        return unified
    return replace(unified, starts=("grouping", ((_UNIFIED, unified.default), (_INDIVIDUAL, first_group.default))))


_RHYTHM_AREA = {
    name: _by_grouping(unified, first_group)
    for (name, unified), first_group in zip(
        _rhythm_area(start_x=0, block_length=5, start_y=1, end_y=_ROWS, frequency=3, same_colour=1).items(),
        _rhythm_area(start_x=0, block_length=3, start_y=1, end_y=_ROWS, frequency=1, same_colour=0).values(),
        strict=True,
    )
}
_SECOND_GROUP = {
    f"second_{name}": replace(spec, label=f"Group 2 {spec.label}", wire=_unwritten, when=("grouping", _INDIVIDUAL))
    for name, spec in _rhythm_area(
        start_x=20, block_length=3, start_y=1, end_y=_ROWS, frequency=1, same_colour=0
    ).items()
}
_RHYTHM = {
    "grouping": _Setting(
        "Group Effect",
        _UNIFIED,
        _UNIFIED,
        _INDIVIDUAL,
        ("Unified", "Individual"),
        _Enum(_WIRE.RhythmGrouping, "grouping"),
    ),
    **_RHYTHM_AREA,
    **_SECOND_GROUP,
}


def _check_rhythm_area(area: Any, group: str) -> None:
    if area.end_y - area.start_y < max(10, area.block_length + 5):
        raise EffectError(f"{group}'s Y-axis range must span at least 10 rows and 5 more than the block length")


def _rhythm(options: Any, content: Mapping[str, Any], colours: _Colours, settings: Mapping[str, _Setting]) -> int:
    individual = options.grouping == _WIRE.RhythmGrouping.individual
    _check_rhythm_area(options, "group 1" if individual else "Rhythm")
    if not individual:
        if hidden := sorted(_SECOND_GROUP.keys() & content.keys()):
            raise EffectError(f"unified Rhythm has no {', '.join(hidden)}")
        return 0
    group = options.group = child(_WIRE.RhythmGroup, options)
    setattr(group, "first_palette", _palette(group, colours.palette))  # noqa: B010  # a wire field nothing reads back
    for name in _RHYTHM_AREA:
        setattr(group, name, _value(content, f"second_{name}", settings[f"second_{name}"]))
    _check_rhythm_area(group, "group 2")
    written = _palette_size(colours.palette) + len(_RHYTHM_AREA)
    colours.palette = colours.secondary
    return written


_UNDULATE = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.undulate),
    key="undulate",
    label="Undulate",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Undulate,
    style_type=_WIRE.UndulateStyle,
    secondary_bounds=(1, 8),
    secondary_default="palette",
    secondary_label="Group 2 colors",
    secondary_when=("grouping", _INDIVIDUAL),
    style_fields=(
        _StyleFields(
            _style(_WIRE.UndulateStyle.rhythm, "Ribbon", 1), "rhythm", _WIRE.Rhythm, _RHYTHM, _rhythm, secondary=True
        ),
        _StyleFields(
            _style(_WIRE.UndulateStyle.wave_crest, "Mountain Peak", 1),
            "wave_crest",
            _WIRE.WaveCrest,
            {
                "max_point": _Setting("Max Point", _ROWS, 10, _ROWS),
                "frequency": _frequency(3),
                "same_colour": _same_colour(0),
            },
        ),
        _StyleFields(
            _style(_WIRE.UndulateStyle.flame, "Flame", 1),
            "flame",
            _WIRE.Flame,
            {"direction": _Setting("Direction", 1, 1, 2, _UP_DOWN, _Enum(_WIRE.CoverDirection, "direction"))},
        ),
        _StyleFields(
            _style(_WIRE.UndulateStyle.double_helix, "Double Helix", 2),
            "double_helix",
            _WIRE.DoubleHelix,
            {"frequency": _frequency(4), "trail": _Setting("Trail Effect", 2, 0, 2, _TRAIL)},
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.UndulateStyle.rhythm),
    style_label="Style",
)

_SPIN = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.spin),
    key="spin",
    label="Spin",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Spin,
    style_type=_WIRE.SpinStyle,
    style_fields=(
        _StyleFields(
            _style(_WIRE.SpinStyle.lollipop, "Lollipop", 1), "lollipop", _WIRE.Lollipop, {"portions": _portions(3)}
        ),
        _StyleFields(
            _style(_WIRE.SpinStyle.windmill, "Windmill", 1),
            "windmill",
            _WIRE.Windmill,
            {
                "portions": _portions(3),
                "centre": _Setting(_CENTRE_TITLE, 2, 0, 4, _CENTRES, _centre, palette_min=_ADVANCED_SPIN_COLOURS),
            },
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.SpinStyle.lollipop),
    style_label="Style",
)

_D = _WIRE.EffectDirection
_POINTED = frozenset((_D.around_point, _D.into_point, _D.out_of_point))
_POINT_SIZE = 3
_SHAPES = ("Round", "Rectangle", "Rhomb")
_POINT_NAMES = (
    "Upper left",
    "Top center",
    "Upper right",
    "Left center",
    "Center",
    "Right center",
    "Bottom left",
    "Bottom center",
    "Bottom right",
)


def _point_settings(shape: int, point: int) -> dict[str, _Setting]:
    return {
        "point_shape": _Setting("Shape", shape, 0, 2, _SHAPES, _unwritten),
        "point": _Setting(_CENTRE_TITLE, point, 0, len(_POINT_NAMES) - 1, _POINT_NAMES, _unwritten),
    }


def _value(content: Mapping[str, Any], name: str, spec: _Setting, start: int | None = None) -> int:
    if name in content:
        return integer(content, name, spec.low, spec.high)
    return spec.default if start is None else start


def _point(options: Any, content: Mapping[str, Any], _colours: _Colours, settings: Mapping[str, _Setting]) -> int:
    if options.direction not in _POINTED:
        return 0
    shape, index = (_value(content, name, settings[name]) for name in ("point_shape", "point"))
    point = options.point = child(_WIRE.DirectionPoint, options)
    point.shape = _WIRE.PointShape(shape)
    point.x = (0, _COLUMNS // 2, _COLUMNS - 1)[index % 3]
    point.y = (_ROWS - 1, _ROWS // 2, 0)[index // 3]
    return _POINT_SIZE


_DIRECTION_NAMES = {
    _D.up: "Up",
    _D.down: "Down",
    _D.left: "Left",
    _D.right: "Right",
    _D.to_middle_vertically: "Up-and-down Gathering",
    _D.to_middle_horizontally: "Left-and-right Gathering",
    _D.around_point: "Gathering/Diffusion",
    _D.into_point: "Gather",
    _D.out_of_point: "Diffuse",
    _D.snake_from_bottom_left: "Snake from bottom left",
    _D.snake_from_top_left: "Snake from top left",
    _D.snake_from_top_right: "Snake from top right",
    _D.snake_from_bottom_right: "Snake from bottom right",
    _D.converge_clockwise: "Converge clockwise",
    _D.converge_anticlockwise: "Converge counterclockwise",
    _D.spread_anticlockwise: "Spread counterclockwise",
    _D.spread_clockwise: "Spread clockwise",
}


def _directions(default: Any, directions: tuple[Any, ...]) -> _Setting:
    return _Setting(
        "Direction",
        directions.index(default),
        0,
        len(directions) - 1,
        tuple(_DIRECTION_NAMES[direction] for direction in directions),
        _Pick("direction", directions),
    )


_FLOWING = (_D.to_middle_vertically, _D.to_middle_horizontally, _D.around_point)
_LAYERING = (_D.up, _D.down, _D.left, _D.right, _D.into_point, _D.out_of_point)

_FLOW = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.flow),
    key="flow",
    label="Flow",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Flow,
    style_type=_WIRE.FlowStyle,
    style_fields=(
        _StyleFields(
            _style(_WIRE.FlowStyle.flexing, "Flexing", 1),
            "flexing",
            _WIRE.Flexing,
            {
                "progressive_brightness": _switch("Progressive Brightness", 1),
                "middle_direction": _directions(_D.around_point, _FLOWING),
                **_point_settings(shape=0, point=4),
            },
            _point,
        ),
        _StyleFields(
            _style(_WIRE.FlowStyle.layer, "Rippling", 1),
            "layer",
            _WIRE.Layer,
            {
                "block_length": _block_length(2, 30),
                "direction": _directions(_D.out_of_point, _LAYERING),
                **_point_settings(shape=0, point=4),
                "gradient": _gradient(1),
            },
            _point,
        ),
        _StyleFields(
            _style(_WIRE.FlowStyle.fill, "Rise & Fall", 1),
            "fill",
            _WIRE.Fill,
            {
                "circuit": _switch("Circuit", 1),
                "direction": _directions(_D.into_point, _LAYERING),
                **_point_settings(shape=0, point=4),
                "gradient": _gradient(1),
            },
            _point,
        ),
        _StyleFields(
            _style(_WIRE.FlowStyle.alternate, "Alternate", 1),
            "alternate",
            _WIRE.Alternate,
            {
                "middle_direction": _directions(_D.around_point, _FLOWING),
                **_point_settings(shape=0, point=4),
                "gradient": _gradient(1),
            },
            _point,
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.FlowStyle.flexing),
    style_label="Style",
)


def _background(options: Any, _content: Mapping[str, Any], colours: _Colours, _settings: Mapping[str, _Setting]) -> int:
    options.background = rgb_node(options, colours.secondary[0])
    return _RGB_SIZE


_GEOMETRY_SHAPE_SIZE = 2
_GEOMETRY_SHAPES = 3


def _shapes(options: Any, content: Mapping[str, Any], _colours: _Colours, settings: Mapping[str, _Setting]) -> int:
    count = _value(content, "shapes", settings["shapes"])
    options.shapes = []
    for index in range(1, count + 1):
        shape = child(_WIRE.GeometryShape, options)
        for name, wire in (("shape", _WIRE.PointShape), ("radius", int)):
            setattr(shape, name, wire(_value(content, f"{name}_{index}", settings[f"{name}_{index}"])))
        options.shapes.append(shape)
    return _GEOMETRY_SHAPE_SIZE * count


def _geometry_shape(index: int, shape: int, radius: int) -> dict[str, _Setting]:
    return {
        f"shape_{index}": _Setting(f"Shape {index}", shape, 0, 2, _SHAPES, _unwritten),
        f"radius_{index}": _Setting(f"Shape {index} Radius", radius, 3, 6, wire=_unwritten),
    }


_QUANTITY = "Quantity"

_RANDOM = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.random),
    key="random",
    label="Random",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Random,
    style_type=_WIRE.RandomStyle,
    secondary_bounds=(1, 1),
    secondary_default=(1, 1, 1),
    secondary_label="Background color",
    style_fields=(
        _StyleFields(
            _style(_WIRE.RandomStyle.bouncing_ball, "Bouncing Ball", 1),
            "bouncing_ball",
            _WIRE.BouncingBall,
            {"quantity": _Setting(_QUANTITY, 3, 1, 3), "trail": _Setting("Trail Effect", 1, 0, 2, _TRAIL)},
        ),
        _StyleFields(
            _style(_WIRE.RandomStyle.bloom, "Bloom", 1),
            "bloom",
            _WIRE.Bloom,
            {
                "radius": _Setting("Radius", 3, 1, 5),
                "bloom_all": _switch("Bloom All", 1),
                "bloom_quantity": _Setting(_QUANTITY, 8, 1, 10, wire=lambda value: {"quantity": value}),
                "same_colour": _same_colour(0),
                "brightness": _Setting("Brightness", 10, 1, 15),
            },
            _background,
            secondary=True,
        ),
        _StyleFields(
            _style(_WIRE.RandomStyle.greedy_snake, "Greedy Snake", 1),
            "greedy_snake",
            _WIRE.GreedySnake,
            {"bean_quantity": _Setting(_QUANTITY, 15, 1, 15, wire=lambda value: {"quantity": value})},
        ),
        _StyleFields(
            _style(_WIRE.RandomStyle.candy_crush, "Candy Crush", 3),
            "candy_crush",
            _WIRE.CandyCrush,
            {
                "rectangle_size": _Setting(
                    "Rectangle Size",
                    0,
                    0,
                    2,
                    ("Small", "Medium", "Large"),
                    _Enum(_WIRE.RectangleSize, "rectangle_size"),
                )
            },
        ),
        _StyleFields(
            _style(_WIRE.RandomStyle.fireworks, "Fireworks", 1),
            "fireworks",
            _WIRE.Fireworks,
            {},
            _background,
            timed=False,
            secondary=True,
        ),
        _StyleFields(
            _style(_WIRE.RandomStyle.geometry, "Bounce", 1),
            "geometry",
            _WIRE.Geometry,
            {
                "shapes": _Setting("Number of Shape", 3, 1, _GEOMETRY_SHAPES, wire=lambda value: {"num_shapes": value}),
                **_geometry_shape(1, shape=0, radius=3),
                **_geometry_shape(2, shape=1, radius=3),
                **_geometry_shape(3, shape=2, radius=3),
                "solid": _switch("Solid", 1),
            },
            _shapes,
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.RandomStyle.bouncing_ball),
    style_label="Style",
)


def _stacked(block_length: int, direction: Any, gradient: int, same_colour: int | None = None) -> dict[str, _Setting]:
    return {
        "block_length": _block_length(block_length, _ROWS),
        **({} if same_colour is None else {"same_colour": _same_colour(same_colour)}),
        "direction": _directions(direction, _LAYERING),
        **_point_settings(shape=0, point=4),
        "gradient": _gradient(gradient),
    }


_STACKING = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.stacking),
    key="stacking",
    label="Stacking",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Stacking,
    style_type=_WIRE.StackingStyle,
    style_fields=(
        _StyleFields(
            _style(_WIRE.StackingStyle.layer, "Layer", 1),
            "layer",
            _WIRE.Layer,
            _stacked(2, _D.out_of_point, 1),
            _point,
        ),
        _StyleFields(
            _style(_WIRE.StackingStyle.fill, "Fill", 1), "fill", _WIRE.Layer, _stacked(2, _D.out_of_point, 1), _point
        ),
        _StyleFields(
            _style(_WIRE.StackingStyle.fade, "Fade", 1),
            "fade",
            _WIRE.Fade,
            _stacked(2, _D.out_of_point, 1, same_colour=0),
            _point,
        ),
        _StyleFields(
            _style(_WIRE.StackingStyle.release, "Release", 1),
            "release",
            _WIRE.Fade,
            _stacked(2, _D.out_of_point, 1, same_colour=0),
            _point,
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.StackingStyle.layer),
    style_label="Style",
)

_TRACING = tuple(_D(code) for code in range(int(_D.snake_from_bottom_left), int(_D.spread_clockwise) + 1))
_BLOCK_STEP = 10
_LINE_LENGTHS = tuple(str(length) for length in range(_BLOCK_STEP, 6 * _BLOCK_STEP, _BLOCK_STEP))


def _line_wire(value: int) -> dict[str, Any]:
    return {"block_length": value * _BLOCK_STEP}


def _line_length(length: int) -> _Setting:
    return _Setting("Color Block Length", length // _BLOCK_STEP, 1, len(_LINE_LENGTHS), _LINE_LENGTHS, _line_wire)


_LINEARITY = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.linearity),
    key="linearity",
    label="Linearity",
    rate="speed",
    speed_min=0,
    speed_max=100,
    supports_multi=False,
    palette_min=1,
    speed_default=50,
    body_type=_WIRE.Linearity,
    style_type=_WIRE.LinearityStyle,
    style_fields=(
        _StyleFields(
            _style(_WIRE.LinearityStyle.pixel, "Pixel", 1),
            "pixel",
            _WIRE.Pixel,
            {
                "block_length": _line_length(10),
                "direction": _directions(_D.snake_from_bottom_left, _TRACING),
                "gradient": _gradient(1),
            },
        ),
        _StyleFields(
            _style(_WIRE.LinearityStyle.splice, "Splice", 1),
            "splice",
            _WIRE.Splice,
            {
                "block_length": _line_length(10),
                "same_colour": _same_colour(0),
                "direction": _directions(_D.converge_anticlockwise, _TRACING),
                "gradient": _gradient(0),
            },
        ),
        _StyleFields(
            _style(_WIRE.LinearityStyle.padding, "Padding", 1),
            "padding",
            _WIRE.Padding,
            {
                "progressive_brightness": _switch("Progressive Brightness", 1),
                "direction": _directions(_D.snake_from_bottom_left, _TRACING),
            },
        ),
        _StyleFields(
            _style(_WIRE.LinearityStyle.vibrate, "Vibrate", 1),
            "vibrate",
            _WIRE.Vibrate,
            {"block_length": _line_length(10), "direction": _directions(_D.snake_from_bottom_left, _TRACING)},
        ),
    ),
    palette_max=8,
    start_style=int(_WIRE.LinearityStyle.pixel),
    style_label="Style",
)

PALETTE = PaletteSpec(
    families=(_UNDULATE, _SPIN, _FLOW, _RANDOM, _STACKING, _LINEARITY, _SMUDGE),
    own_subtype=Subtype.curtain_animation,
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=1,
    combined_families=SAME_FAMILIES,
)
