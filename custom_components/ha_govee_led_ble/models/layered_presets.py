"""Family-specific layered effect presets."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from ..protocol.writers.effect_bodies import LayerSelection
from .editing import EffectError, integer, rgb
from .music import Rgb
from .upload_terms import LayeredReply


@dataclass(frozen=True)
class LayeredAreaSpec:
    start_tenths: int
    width_tenths: int


@dataclass(frozen=True)
class LayeredDistributionSpec:
    backwards: bool
    method: int
    unknown_extensions: int = 0


@dataclass(frozen=True)
class LayeredMovementSpec:
    direction: int
    distance: int
    enabled: bool
    enter_exit: bool
    speed: int
    unknown_high: int = 0
    unknown_middle: int = 0


@dataclass(frozen=True)
class LayeredBrightnessBlock:
    brightest_retention: int
    change_speed: int
    darkest_retention: int
    order: int
    scope_high: int
    scope_low: int


@dataclass(frozen=True)
class LayeredLayerSpec:
    area: LayeredAreaSpec
    brightness_gradient: bool
    brightness_blocks: tuple[LayeredBrightnessBlock, ...]
    colour_retention: int
    colour_speed: int
    distribution: LayeredDistributionSpec
    overall_movement: LayeredMovementSpec
    palette: tuple[Rgb, ...]
    priority: int
    selected_movement: LayeredMovementSpec
    selection: LayerSelection
    brightness_algorithm: int = field(kw_only=True)
    unknown_type_high: int = 0
    unknown_type_low: int = 0
    excess: bytes = b""


@dataclass(frozen=True, slots=True)
class FillParameter:
    """One count of a fill pattern.  It may be at most `at_most`, and at most the applied area's ICs over `share`,
    less `less`."""

    key: Literal["quantity", "param_1", "param_2", "distance"]  # quantity spans both selection bytes
    label: str
    minimum: int = field(kw_only=True)
    share: int | None = field(kw_only=True)  # None: the ICs do not limit it
    less: int = field(kw_only=True)
    at_most: int = field(kw_only=True)
    start: int | None = field(kw_only=True)  # None: the most it may be
    not_above: str | None = field(default=None, kw_only=True)  # the key whose value it may not pass
    not_below: str | None = field(default=None, kw_only=True)

    def opening(self, lights: int | None) -> int:
        """What a new layer, which covers every IC, starts with."""
        if self.start is not None:
            return self.start
        if self.share is None or lights is None:
            return self.at_most
        return min(self.at_most, max(0, lights // self.share - self.less))


@dataclass(frozen=True, slots=True)
class FillPattern:
    """One way a Studio layer picks its ICs, by selection type code."""

    type: int
    label: str
    parameters: tuple[FillParameter, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class LayerCounts:
    layers: int
    colours: int  # in each layer
    brightness_patterns: int  # in each layer


@dataclass(frozen=True, slots=True, kw_only=True)
class LayerLimits:
    """What layers made or edited in Studio may hold, and what a new layer starts as."""

    effects: LayerCounts | None  # the user's own layered effects; None: the lamp has no editor for them
    scenes: LayerCounts | None  # edited scenes, the most the lamp's own hold; None: none of its scenes is layered
    fewest_colours: int  # a user may leave a layer with
    blank: LayeredLayerSpec  # what a new layer starts as
    fill_patterns: tuple[FillPattern, ...]  # in menu order
    move_distance: FillParameter  # for either movement
    editor_lights: int | None  # the ICs a count is held to; None: none is known
    brightness_orders: tuple[str, ...]  # their names, by code
    movement_directions: tuple[str, ...]
    brightness_types: tuple[str, str]  # an even brightness's name, then a gradual one's: brightness_gradient
    distributions: tuple[tuple[str, tuple[str, ...]], ...]  # each method's name and its directions' names, by code

    def __post_init__(self) -> None:
        for name, directions in self.distributions:
            if len(directions) not in (0, 2):  # forward then backward, as the wire flag has it
                raise ValueError(f"distribution {name!r} takes no direction, or names forward and backward")


@dataclass(frozen=True, slots=True)
class Colours:
    """A list of colours a template's editor offers."""

    key: str  # saved in effects
    label: str
    fewest: int
    most: int
    start: tuple[Rgb, ...]

    def studio(self) -> dict[str, Any]:
        return {"type": "colours", "key": self.key, "label": self.label, "minimum": self.fewest, "maximum": self.most}

    def read(self, settings: Mapping[str, Any]) -> tuple[Rgb, ...]:
        value = settings[self.key]
        if not isinstance(value, list) or not self.fewest <= len(value) <= self.most:
            raise EffectError(f"{self.label} needs {self.fewest} to {self.most} colours")
        return tuple(rgb(colour, self.label) for colour in value)


@dataclass(frozen=True, slots=True)
class Level:
    """One number a template's editor offers."""

    key: str
    label: str
    lowest: int
    highest: int
    start: int

    def studio(self) -> dict[str, Any]:
        return {"type": "level", "key": self.key, "label": self.label, "minimum": self.lowest, "maximum": self.highest}

    def read(self, settings: Mapping[str, Any]) -> int:
        return integer({self.label: settings[self.key]}, self.label, self.lowest, self.highest)


@dataclass(frozen=True, slots=True)
class Interval:
    """A low and a high number a template's editor offers together."""

    key: str
    label: str
    lowest: int
    highest: int
    start: tuple[int, int]

    def studio(self) -> dict[str, Any]:
        return {
            "type": "interval",
            "key": self.key,
            "label": self.label,
            "minimum": self.lowest,
            "maximum": self.highest,
        }

    def read(self, settings: Mapping[str, Any]) -> tuple[int, int]:
        value = settings[self.key]
        if not isinstance(value, list) or len(value) != len(self.start):
            raise EffectError(f"{self.label} needs a low and a high number")
        ends = {"low": value[0], "high": value[1]}
        low = integer(ends, "low", self.lowest, self.highest)
        return low, integer(ends, "high", low, self.highest)


@dataclass(frozen=True, slots=True)
class Choice:
    """Named choices a template's editor offers."""

    key: str
    label: str
    options: tuple[tuple[str, str], ...]  # the value saved, and the name shown
    start: str = field(kw_only=True)

    def __post_init__(self) -> None:
        if self.start not in self.values:
            raise ValueError(f"{self.label} starts on {self.start!r}, which is not offered")

    @property
    def values(self) -> tuple[str, ...]:
        return tuple(value for value, _name in self.options)

    def studio(self) -> dict[str, Any]:
        options = [{"value": value, "label": name} for value, name in self.options]
        return {"type": "choice", "key": self.key, "label": self.label, "options": options}

    def read(self, settings: Mapping[str, Any]) -> str:
        value = settings[self.key]
        if value not in self.values:
            raise EffectError(f"{self.label} must be one of {', '.join(self.values)}")
        return str(value)


type Setting = Colours | Level | Interval | Choice


@dataclass(frozen=True, slots=True)
class TemplateEditor:
    """What a lamp lets the user change in a template, and the layers those settings make."""

    base: tuple[LayeredLayerSpec, ...]
    apply: Callable[..., Sequence[LayeredLayerSpec]]  # the base layers, then each setting's value in order
    settings: tuple[Setting, ...]

    def __post_init__(self) -> None:
        for part, stated in (
            ("key", [setting.key for setting in self.settings]),
            ("label", [setting.label for setting in self.settings]),
        ):
            if len(set(stated)) != len(stated):
                raise ValueError(f"two template settings share a {part}: {', '.join(stated)}")

    @property
    def most_colours(self) -> int:
        return max(setting.most for setting in self.settings if isinstance(setting, Colours))

    def start(self) -> dict[str, Any]:
        return {setting.key: _plain(setting.start) for setting in self.settings}

    def layers(self, settings: object) -> tuple[LayeredLayerSpec, ...]:
        keys = [setting.key for setting in self.settings]
        if not isinstance(settings, Mapping) or set(settings) != set(keys):
            raise EffectError(f"this template's settings are {', '.join(keys)}")
        return tuple(self.apply(self.base, *(setting.read(settings) for setting in self.settings)))


def _plain(value: Any) -> Any:
    return [_plain(item) for item in value] if isinstance(value, tuple) else value


@dataclass(frozen=True)
class LayeredPreset:
    preset_id: int
    name: str
    category: Literal["effects", "advanced"]
    editor: TemplateEditor
    scene_code: int | None  # None starts it as a hand-made effect
    editor_scene_code: int | None = None
    reply: LayeredReply | None = None

    @property
    def layers(self) -> tuple[LayeredLayerSpec, ...]:
        """The layers before anything is edited."""
        return self.editor.layers(self.editor.start())


def brightness_block(
    brightest: int,
    speed: int,
    darkest: int,
    order: int,
    high: int,
    low: int,
) -> tuple[LayeredBrightnessBlock, ...]:
    return (LayeredBrightnessBlock(brightest, speed, darkest, order, high, low),)


def preset_layer(
    *,
    palette: tuple[Rgb, ...],
    selection: LayerSelection,
    brightness_blocks: tuple[LayeredBrightnessBlock, ...],
    colour_speed: int,
    colour_retention: int,
    priority: int,
    distribution: tuple[bool, int],
    area: tuple[int, int],
    brightness_gradient: bool,
    selected_movement: LayeredMovementSpec,
    overall_movement: LayeredMovementSpec,
    brightness_algorithm: int,
) -> LayeredLayerSpec:
    return LayeredLayerSpec(
        LayeredAreaSpec(*area),
        brightness_gradient,
        brightness_blocks,
        colour_retention,
        colour_speed,
        LayeredDistributionSpec(*distribution),
        overall_movement,
        palette,
        priority,
        selected_movement,
        selection,
        brightness_algorithm=brightness_algorithm,
    )
