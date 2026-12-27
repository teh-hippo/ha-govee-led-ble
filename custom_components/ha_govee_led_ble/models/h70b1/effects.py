"""Advanced effects the curtain builds from its own settings."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..editing import EffectError, integer, rgb
from ..vocab import OwnPaletteFamily, PaletteSpec, PaletteSubstyle

_WIRE = schema_root("h70b1")
_RGB_SIZE = 3
_HEAD_SIZE = 4  # effect length, effect and variant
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

    def fields(self, name: str, value: int) -> dict[str, Any]:
        return {name: value} if self.wire is None else self.wire(value)

    def studio(self, name: str, variants: list[int]) -> dict[str, Any]:
        return {
            "name": name,
            "label": self.label,
            "min": self.low,
            "max": self.high,
            "default": self.default,
            "variants": variants,
            **({"options": list(self.choices)} if self.choices else {}),
            **({"when": _condition(self.when)} if self.when else {}),
        }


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
class _Variant:
    style: PaletteSubstyle
    options: str | None = None  # the field holding this variant's own settings
    options_type: Any = None
    settings: Mapping[str, _Setting] = field(default_factory=dict)
    implied: Callable[[Any, Mapping[str, Any], _Colours], int] | None = None  # writes implied fields, sized
    timed: bool = True
    secondary: bool = False  # takes the family's secondary colours


@dataclass(frozen=True, kw_only=True)
class _CurtainFamily(OwnPaletteFamily):
    body_type: Any
    variant_type: Callable[[int], Any]
    variants: tuple[_Variant, ...] = ()
    secondary_label: str | None = None
    secondary_when: tuple[str, int] | None = None  # the setting and value that show the secondary colours

    def __post_init__(self) -> None:
        object.__setattr__(self, "substyles", tuple(variant.style for variant in self.variants))

    @property
    def controls(self) -> frozenset[str]:  # type: ignore[override]
        return frozenset(name for variant in self.variants for name in variant.settings)

    def studio(self) -> dict[str, Any]:
        settings: dict[tuple[str, _Setting], list[int]] = {}
        for variant in self.variants:
            for name, spec in variant.settings.items():
                settings.setdefault((name, spec), []).append(variant.style.code)
        studio: dict[str, Any] = {"settings": [spec.studio(name, codes) for (name, spec), codes in settings.items()]}
        if secondary := [variant.style.code for variant in self.variants if variant.secondary]:
            studio["secondary_variants"] = secondary
            if self.secondary_label:
                studio["secondary_label"] = self.secondary_label
            if self.secondary_when:
                studio["secondary_when"] = _condition(self.secondary_when)
        return studio if settings else {}

    def _secondary(self, chosen: _Variant, content: Mapping[str, Any]) -> tuple[Rgb, ...]:
        shown = chosen.secondary and self.secondary_bounds is not None
        if shown and self.secondary_when is not None:
            name, value = self.secondary_when
            shown = _value(content, name, chosen.settings[name]) == value
        if not shown or self.secondary_bounds is None:
            if "secondary" in content:
                raise EffectError(f"this {self.label} variant has no secondary colours")
            return ()
        low, high = self.secondary_bounds
        colours = content.get("secondary", [self.secondary_default] if self.secondary_default else [])
        if not isinstance(colours, list) or not low <= len(colours) <= high:
            raise EffectError(f"{chosen.style.label} requires {low} to {high} secondary colours")
        return tuple(rgb(colour, "secondary") for colour in colours)

    def body(self, variant: int, speed: int, palette: tuple[Rgb, ...], content: Mapping[str, Any]) -> bytes:
        chosen = next(entry for entry in self.variants if entry.style.code == variant)
        if extra := sorted(name for name in self.controls & content.keys() if name not in chosen.settings):
            raise EffectError(f"this {self.label} variant has no {', '.join(extra)}")
        colours = _Colours(palette, self._secondary(chosen, content))
        root = _WIRE.CurtainEffect()
        root.effect = _WIRE.CurtainEffectType(self.code)
        body = root.settings = child(self.body_type, root)
        body.variant = self.variant_type(variant)
        written = 0
        if chosen.timed:
            body.speed = speed
            written += 1
        if chosen.options is not None:
            options = child(chosen.options_type, body)
            setattr(body, chosen.options, options)
            for name, spec in chosen.settings.items():
                for attribute, wire in spec.fields(name, _value(content, name, spec)).items():
                    setattr(options, attribute, wire)
                    written += 1
            if chosen.implied is not None:
                written += chosen.implied(options, content, colours)
        body.palette = _palette(body, colours.palette)
        size = _HEAD_SIZE + written + _palette_size(colours.palette)
        root.len_effect = size - 2
        return serialize(root, size)


def _palette_size(colours: tuple[Rgb, ...]) -> int:
    return _PALETTE_HEAD + _RGB_SIZE * len(colours)


def _style(variant: Any, label: str, palette_min: int = 1) -> PaletteSubstyle:
    return PaletteSubstyle(int(variant), variant.name, label, palette_min)


def _enum(enum: Callable[[int], Any], name: str) -> Callable[[int], dict[str, Any]]:
    return lambda value: {name: enum(value)}


_UP_DOWN = ("Up", "Down")
_TRAIL = ("Off", "Weak", "Strong")
_SAME_COLOUR = _Setting("Colour", 0, 0, 1, ("Different color", "Same color"))
_FREQUENCY = _Setting("Frequency", 1, 1, 4)
_CENTRES = ("Top left", "Top right", "Centre", "Bottom left", "Bottom right")
_CENTRE_POINTS = ((0, _ROWS - 1), (_COLUMNS - 1, _ROWS - 1), (_COLUMNS // 2, _ROWS // 2), (0, 0), (_COLUMNS - 1, 0))
_PORTIONS = _Setting("Equal Portions", 3, 2, 10)


def _centre(value: int) -> dict[str, Any]:
    x, y = _CENTRE_POINTS[value]
    return {"centre_x": x, "centre_y": y}


_SMUDGE = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.smudge),
    key="smudge",
    label="Smudge",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Smudge,
    variant_type=_WIRE.SmudgeVariant,
    variants=(
        _Variant(_style(_WIRE.SmudgeVariant.graffiti, "Graffiti")),
        _Variant(
            _style(_WIRE.SmudgeVariant.cover, "Cover"),
            "cover",
            _WIRE.SmudgeCover,
            {
                "colourful": _Setting("Colorful", 1, 0, 1, ("Off", "On")),
                "direction": _Setting("Direction", 2, 1, 2, _UP_DOWN, _enum(_WIRE.CoverDirection, "direction")),
            },
        ),
    ),
)

_RHYTHM_AREA = {
    "start_x": _Setting("Abscissa of the Starting Point", 0, 0, _COLUMNS),
    "block_length": _Setting("Color Block Length", 3, 1, _ROWS - 6),
    "start_y": _Setting("Y-axis Range Start", 1, 1, _ROWS),
    "end_y": _Setting("Y-axis Range End", _ROWS, 1, _ROWS),
    "frequency": _FREQUENCY,
    "same_colour": _SAME_COLOUR,
}
_INDIVIDUAL = int(_WIRE.RhythmGrouping.individual)
_SECOND_GROUP = {
    f"second_{name}": replace(spec, label=f"Group 2 {spec.label}", wire=lambda _: {}, when=("grouping", _INDIVIDUAL))
    for name, spec in _RHYTHM_AREA.items()
}
_RHYTHM = {
    "grouping": _Setting("Group Effect", 1, 1, 2, ("Unified", "Individual"), _enum(_WIRE.RhythmGrouping, "grouping")),
    **_RHYTHM_AREA,
    **_SECOND_GROUP,
}


def _rhythm_area(area: Any, group: str) -> None:
    if area.end_y - area.start_y < max(10, area.block_length + 5):
        raise EffectError(f"{group}'s Y-axis range must span at least 10 rows and 5 more than the block length")


def _rhythm(options: Any, content: Mapping[str, Any], colours: _Colours) -> int:
    individual = options.grouping == _WIRE.RhythmGrouping.individual
    _rhythm_area(options, "group 1" if individual else "Rhythm")
    if not individual:
        if hidden := sorted(_SECOND_GROUP.keys() & content.keys()):
            raise EffectError(f"unified Rhythm has no {', '.join(hidden)}")
        return 0
    group = options.group = child(_WIRE.RhythmGroup, options)
    setattr(group, "first_palette", _palette(group, colours.palette))  # noqa: B010  # a wire field nothing reads back
    for name in _RHYTHM_AREA:
        setattr(group, name, _value(content, f"second_{name}", _SECOND_GROUP[f"second_{name}"]))
    _rhythm_area(group, "group 2")
    written = _palette_size(colours.palette) + len(_RHYTHM_AREA)
    colours.palette = colours.secondary
    return written


_UNDULATE = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.undulate),
    key="undulate",
    label="Undulate",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Undulate,
    variant_type=_WIRE.UndulateVariant,
    secondary_bounds=(1, 8),
    secondary_label="Group 2 colors",
    secondary_when=("grouping", _INDIVIDUAL),
    variants=(
        _Variant(
            _style(_WIRE.UndulateVariant.rhythm, "Rhythm"), "rhythm", _WIRE.Rhythm, _RHYTHM, _rhythm, secondary=True
        ),
        _Variant(
            _style(_WIRE.UndulateVariant.wave_crest, "Wave Crest"),
            "wave_crest",
            _WIRE.WaveCrest,
            {
                "max_point": _Setting("Max Point", _ROWS, 10, _ROWS),
                "frequency": _Setting("Frequency", 3, 1, 4),
                "same_colour": _Setting("Colour", 0, 0, 1, ("Different color", "Same color")),
            },
        ),
        _Variant(
            _style(_WIRE.UndulateVariant.flame, "Flame"),
            "flame",
            _WIRE.Flame,
            {"direction": _Setting("Direction", 1, 1, 2, _UP_DOWN, _enum(_WIRE.CoverDirection, "direction"))},
        ),
        _Variant(
            _style(_WIRE.UndulateVariant.double_helix, "Double Helix", 2),
            "double_helix",
            _WIRE.DoubleHelix,
            {"frequency": _Setting("Frequency", 4, 1, 4), "trail": _Setting("Trail Effect", 2, 0, 2, _TRAIL)},
        ),
    ),
)

_SPIN = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.spin),
    key="spin",
    label="Spin",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Spin,
    variant_type=_WIRE.SpinVariant,
    variants=(
        _Variant(
            _style(_WIRE.SpinVariant.lollipop, "Lollipop", 2), "lollipop", _WIRE.Lollipop, {"portions": _PORTIONS}
        ),
        _Variant(
            _style(_WIRE.SpinVariant.windmill, "Windmill", 2),
            "windmill",
            _WIRE.Windmill,
            {"portions": _PORTIONS, "centre": _Setting("Effect Center Point", 2, 0, 4, _CENTRES, _centre)},
        ),
    ),
)

_D = _WIRE.EffectDirection
_POINTED = frozenset((_D.around_point, _D.into_point, _D.out_of_point))
_POINT_SIZE = 3
_POINT_SHAPE = _Setting("Point Shape", 0, 0, 2, ("Round", "Rectangle", "Diamond"), lambda _: {})
_POINT_NAMES = (
    "Top left",
    "Top",
    "Top right",
    "Left",
    "Centre",
    "Right",
    "Bottom left",
    "Bottom",
    "Bottom right",
)
_POINT = _Setting("Effect Center Point", 4, 0, len(_POINT_NAMES) - 1, _POINT_NAMES, lambda _: {})
_POINT_SETTINGS = {"point_shape": _POINT_SHAPE, "point": _POINT}


def _value(content: Mapping[str, Any], name: str, spec: _Setting) -> int:
    return integer(content, name, spec.low, spec.high) if name in content else spec.default


def _point(options: Any, content: Mapping[str, Any], _colours: _Colours) -> int:
    if options.direction not in _POINTED:
        return 0
    shape, index = (_value(content, name, spec) for name, spec in _POINT_SETTINGS.items())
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
    _D.to_middle_vertically: "Top and bottom to middle",
    _D.to_middle_horizontally: "Sides to middle",
    _D.around_point: "In and out around a point",
    _D.into_point: "Into a point",
    _D.out_of_point: "Out of a point",
    _D.snake_from_bottom_left: "Snake from bottom left",
    _D.snake_from_top_left: "Snake from top left",
    _D.snake_from_top_right: "Snake from top right",
    _D.snake_from_bottom_right: "Snake from bottom right",
    _D.converge_clockwise: "Converge clockwise",
    _D.converge_anticlockwise: "Converge anticlockwise",
    _D.spread_anticlockwise: "Spread anticlockwise",
    _D.spread_clockwise: "Spread clockwise",
}


def _directions(*directions: Any) -> _Setting:
    return _Setting(
        "Direction",
        0,
        0,
        len(directions) - 1,
        tuple(_DIRECTION_NAMES[direction] for direction in directions),
        lambda value: {"direction": directions[value]},
    )


_FLOWING = _directions(_D.to_middle_vertically, _D.to_middle_horizontally, _D.around_point)
_LAYERING = _directions(_D.up, _D.down, _D.left, _D.right, _D.into_point, _D.out_of_point)
_ON_OFF = ("Off", "On")
_GRADIENT = _Setting("Gradient Effect", 1, 0, 1, _ON_OFF)
_BLOCK_LENGTH = _Setting("Color Block Length", 1, 1, 50)
_LAYERED = {"block_length": _BLOCK_LENGTH, "direction": _LAYERING, **_POINT_SETTINGS, "gradient": _GRADIENT}

_FLOW = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.flow),
    key="flow",
    label="Flow",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Flow,
    variant_type=_WIRE.FlowVariant,
    variants=(
        _Variant(
            _style(_WIRE.FlowVariant.flexing, "Flexing"),
            "flexing",
            _WIRE.Flexing,
            {
                "progressive_brightness": _Setting("Progressive Brightness", 1, 0, 1, _ON_OFF),
                "middle_direction": _FLOWING,
                **_POINT_SETTINGS,
            },
            _point,
        ),
        _Variant(
            _style(_WIRE.FlowVariant.layer, "Layer"),
            "layer",
            _WIRE.Layer,
            _LAYERED,
            _point,
        ),
        _Variant(
            _style(_WIRE.FlowVariant.fill, "Fill"),
            "fill",
            _WIRE.Fill,
            {
                "circuit": _Setting("Circuit", 1, 0, 1, _ON_OFF),
                "direction": _LAYERING,
                **_POINT_SETTINGS,
                "gradient": _GRADIENT,
            },
            _point,
        ),
        _Variant(
            _style(_WIRE.FlowVariant.alternate, "Alternate"),
            "alternate",
            _WIRE.Alternate,
            {"middle_direction": _FLOWING, **_POINT_SETTINGS, "gradient": _GRADIENT},
            _point,
        ),
    ),
)


def _background(options: Any, _content: Mapping[str, Any], colours: _Colours) -> int:
    options.background = rgb_node(options, colours.secondary[0])
    return _RGB_SIZE


_GEOMETRY_SHAPE_SIZE = 2
_SHAPE_COUNT = _Setting("Number of Shape", 1, 1, 3, wire=lambda value: {"num_shapes": value})
_SHAPE_SETTINGS = {
    f"{name}_{index}": spec
    for index in range(1, _SHAPE_COUNT.high + 1)
    for name, spec in (
        ("shape", _Setting(f"Shape {index}", 0, 0, 2, ("Round", "Rectangle", "Rhomb"), lambda _: {})),
        ("radius", _Setting(f"Shape {index} Radius", 3, 3, 6, wire=lambda _: {})),
    )
}


def _shapes(options: Any, content: Mapping[str, Any], _colours: _Colours) -> int:
    count = _value(content, "shapes", _SHAPE_COUNT)
    options.shapes = []
    for index in range(1, count + 1):
        shape = child(_WIRE.GeometryShape, options)
        for name, wire in (("shape", _WIRE.PointShape), ("radius", int)):
            setattr(shape, name, wire(_value(content, f"{name}_{index}", _SHAPE_SETTINGS[f"{name}_{index}"])))
        options.shapes.append(shape)
    return _GEOMETRY_SHAPE_SIZE * count


_QUANTITY = "Quantity"

_RANDOM = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.random),
    key="random",
    label="Random",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Random,
    variant_type=_WIRE.RandomVariant,
    secondary_bounds=(1, 1),
    secondary_default=(0, 0, 0),
    secondary_label="Background color",
    variants=(
        _Variant(
            _style(_WIRE.RandomVariant.bouncing_ball, "Bouncing Ball", 2),
            "bouncing_ball",
            _WIRE.BouncingBall,
            {"quantity": _Setting(_QUANTITY, 3, 1, 3), "trail": _Setting("Trail Effect", 1, 0, 2, _TRAIL)},
        ),
        _Variant(
            _style(_WIRE.RandomVariant.bloom, "Bloom"),
            "bloom",
            _WIRE.Bloom,
            {
                "radius": _Setting("Radius", 1, 1, 5),
                "bloom_all": _Setting("Bloom All", 1, 0, 1, _ON_OFF),
                "bloom_quantity": _Setting(_QUANTITY, 1, 1, 10, wire=lambda value: {"quantity": value}),
                "same_colour": _SAME_COLOUR,
                "brightness": _Setting("Brightness", 10, 1, 15),
            },
            _background,
            secondary=True,
        ),
        _Variant(
            _style(_WIRE.RandomVariant.greedy_snake, "Greedy Snake"),
            "greedy_snake",
            _WIRE.GreedySnake,
            {"bean_quantity": _Setting(_QUANTITY, 1, 1, 15, wire=lambda value: {"quantity": value})},
        ),
        _Variant(
            _style(_WIRE.RandomVariant.candy_crush, "Candy Crush"),
            "candy_crush",
            _WIRE.CandyCrush,
            {
                "rectangle_size": _Setting(
                    "Rectangle Size",
                    0,
                    0,
                    2,
                    ("Small", "Medium", "Large"),
                    _enum(_WIRE.RectangleSize, "rectangle_size"),
                )
            },
        ),
        _Variant(
            _style(_WIRE.RandomVariant.fireworks, "Fireworks"),
            "fireworks",
            _WIRE.Fireworks,
            {},
            _background,
            timed=False,
            secondary=True,
        ),
        _Variant(
            _style(_WIRE.RandomVariant.geometry, "Geometry"),
            "geometry",
            _WIRE.Geometry,
            {"shapes": _SHAPE_COUNT, **_SHAPE_SETTINGS, "solid": _Setting("Solid", 1, 0, 1, _ON_OFF)},
            _shapes,
        ),
    ),
)

_FADING = {"block_length": _BLOCK_LENGTH, "same_colour": _SAME_COLOUR, **_LAYERED}

_STACKING = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.stacking),
    key="stacking",
    label="Stacking",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Stacking,
    variant_type=_WIRE.StackingVariant,
    variants=(
        _Variant(_style(_WIRE.StackingVariant.layer, "Layer"), "layer", _WIRE.Layer, _LAYERED, _point),
        _Variant(_style(_WIRE.StackingVariant.fill, "Fill"), "fill", _WIRE.Layer, _LAYERED, _point),
        _Variant(_style(_WIRE.StackingVariant.fade, "Fade"), "fade", _WIRE.Fade, _FADING, _point),
        _Variant(_style(_WIRE.StackingVariant.release, "Release"), "release", _WIRE.Fade, _FADING, _point),
    ),
)

_TRACING = _directions(*(_D(code) for code in range(int(_D.snake_from_bottom_left), int(_D.spread_clockwise) + 1)))
_BLOCK_STEP = 10
_LINE_LENGTHS = tuple(str(length) for length in range(_BLOCK_STEP, 6 * _BLOCK_STEP, _BLOCK_STEP))
_LINE_LENGTH = _Setting(
    "Color Block Length", 1, 1, len(_LINE_LENGTHS), _LINE_LENGTHS, lambda value: {"block_length": value * _BLOCK_STEP}
)

_LINEARITY = _CurtainFamily(
    code=int(_WIRE.CurtainEffectType.linearity),
    key="linearity",
    label="Linearity",
    supports_multi=False,
    speed_default=50,
    body_type=_WIRE.Linearity,
    variant_type=_WIRE.LinearityVariant,
    variants=(
        _Variant(
            _style(_WIRE.LinearityVariant.pixel, "Pixel"),
            "pixel",
            _WIRE.Pixel,
            {"block_length": _LINE_LENGTH, "direction": _TRACING, "gradient": _GRADIENT},
        ),
        _Variant(
            _style(_WIRE.LinearityVariant.splice, "Splice"),
            "splice",
            _WIRE.Splice,
            {"block_length": _LINE_LENGTH, "same_colour": _SAME_COLOUR, "direction": _TRACING, "gradient": _GRADIENT},
        ),
        _Variant(
            _style(_WIRE.LinearityVariant.padding, "Padding"),
            "padding",
            _WIRE.Padding,
            {"progressive_brightness": _Setting("Progressive Brightness", 1, 0, 1, _ON_OFF), "direction": _TRACING},
        ),
        _Variant(
            _style(_WIRE.LinearityVariant.vibrate, "Vibrate"),
            "vibrate",
            _WIRE.Vibrate,
            {"block_length": _LINE_LENGTH, "direction": _TRACING},
        ),
    ),
)

PALETTE = PaletteSpec(
    families=(_UNDULATE, _SPIN, _FLOW, _RANDOM, _STACKING, _LINEARITY, _SMUDGE), own_subtype=Subtype.curtain_animation
)
