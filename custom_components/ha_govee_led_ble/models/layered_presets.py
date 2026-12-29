"""Family-specific layered effect presets."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from ..protocol.writers.effect_bodies import LayerSelection
from .editing import EffectError, integer, rgb
from .music import Rgb

type LayeredReply = Literal["status", "prefix_status"]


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
    brightness_algorithm: int = 0
    unknown_type_high: int = 0
    unknown_type_low: int = 0
    excess: bytes = b""


@dataclass(frozen=True, slots=True, kw_only=True)
class LayerLimits:
    """What a layered effect made or edited in Studio may hold, and what a new layer starts as."""

    layers: int
    colours: int  # in each layer
    brightness_patterns: int  # in each layer
    blank: LayeredLayerSpec  # what a new layer starts as
    brightness_orders: tuple[str, ...]  # their names, by code
    movement_directions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Colours:
    """A list of colours a template's editor offers."""

    label: str
    fewest: int
    most: int
    start: tuple[Rgb, ...]

    def studio(self) -> dict[str, Any]:
        return {"type": "colours", "label": self.label, "minimum": self.fewest, "maximum": self.most}

    def read(self, settings: Mapping[str, Any]) -> tuple[Rgb, ...]:
        value = settings[self.label]
        if not isinstance(value, list) or not self.fewest <= len(value) <= self.most:
            raise EffectError(f"{self.label} needs {self.fewest} to {self.most} colours")
        return tuple(rgb(colour, self.label) for colour in value)


@dataclass(frozen=True, slots=True)
class Level:
    """One number a template's editor offers."""

    label: str
    lowest: int
    highest: int
    start: int

    def studio(self) -> dict[str, Any]:
        return {"type": "level", "label": self.label, "minimum": self.lowest, "maximum": self.highest}

    def read(self, settings: Mapping[str, Any]) -> int:
        return integer(settings, self.label, self.lowest, self.highest)


@dataclass(frozen=True, slots=True)
class Interval:
    """A low and a high number a template's editor offers together."""

    label: str
    lowest: int
    highest: int
    start: tuple[int, int]

    def studio(self) -> dict[str, Any]:
        return {"type": "interval", "label": self.label, "minimum": self.lowest, "maximum": self.highest}

    def read(self, settings: Mapping[str, Any]) -> tuple[int, int]:
        value = settings[self.label]
        if not isinstance(value, list) or len(value) != len(self.start):
            raise EffectError(f"{self.label} needs a low and a high number")
        ends = {"low": value[0], "high": value[1]}
        low = integer(ends, "low", self.lowest, self.highest)
        return low, integer(ends, "high", low, self.highest)


@dataclass(frozen=True, slots=True)
class Choice:
    """Named choices a template's editor offers."""

    label: str
    options: tuple[str, ...]
    start: str = field(kw_only=True)

    def __post_init__(self) -> None:
        if self.start not in self.options:
            raise ValueError(f"{self.label} starts on {self.start!r}, which is not offered")

    def studio(self) -> dict[str, Any]:
        return {"type": "choice", "label": self.label, "options": list(self.options)}

    def read(self, settings: Mapping[str, Any]) -> str:
        value = settings[self.label]
        if value not in self.options:
            raise EffectError(f"{self.label} must be one of {', '.join(self.options)}")
        return str(value)


type Setting = Colours | Level | Interval | Choice


@dataclass(frozen=True, slots=True)
class TemplateEditor:
    """What a lamp lets the user change in a template, and the layers those settings make."""

    base: tuple[LayeredLayerSpec, ...]
    apply: Callable[..., Sequence[LayeredLayerSpec]]  # the base layers, then each setting's value in order
    settings: tuple[Setting, ...]

    @property
    def most_colours(self) -> int:
        return max(setting.most for setting in self.settings if isinstance(setting, Colours))

    def start(self) -> dict[str, Any]:
        return {setting.label: _plain(setting.start) for setting in self.settings}

    def layers(self, settings: object) -> tuple[LayeredLayerSpec, ...]:
        labels = [setting.label for setting in self.settings]
        if not isinstance(settings, Mapping) or set(settings) != set(labels):
            raise EffectError(f"this template's settings are {', '.join(labels)}")
        return tuple(self.apply(self.base, *(setting.read(settings) for setting in self.settings)))


def _plain(value: Any) -> Any:
    return [_plain(item) for item in value] if isinstance(value, tuple) else value


@dataclass(frozen=True)
class LayeredPreset:
    preset_id: int
    name: str
    category: Literal["effects", "advanced"]
    editor: TemplateEditor
    scene_code: int | None = None
    editor_scene_code: int | None = None
    reply: LayeredReply | None = None

    @property
    def layers(self) -> tuple[LayeredLayerSpec, ...]:
        """The layers before anything is edited."""
        return self.editor.layers(self.editor.start())


_NO_MOVEMENT = LayeredMovementSpec(0, 0, False, False, 0)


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
    priority: int = 0,
    distribution: tuple[bool, int] = (False, 0),
    area: tuple[int, int] = (0, 0),
    brightness_gradient: bool = False,
    selected_movement: LayeredMovementSpec = _NO_MOVEMENT,
    overall_movement: LayeredMovementSpec = _NO_MOVEMENT,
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
    )
