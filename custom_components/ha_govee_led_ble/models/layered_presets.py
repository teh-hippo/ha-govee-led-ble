"""Family-specific layered effect presets."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from ..protocol.writers.effect_bodies import Layer, LayerSelection, QuantitySelection, RandomSelection
from .authoring import STANDARD_PALETTE
from .music import Rgb

type LayeredReply = Literal["status", "prefix_status"]

_BLOOM_LAYERS = 4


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


@dataclass(frozen=True)
class LayeredPreset:
    preset_id: int
    name: str
    category: Literal["effects", "multi-layered", "advanced"]
    layers: tuple[LayeredLayerSpec, ...]
    scene_code: int | None = None
    editor_scene_code: int | None = None
    reply: LayeredReply | None = None
    refit: Callable[[Sequence[Layer], int], list[Layer]] | None = None  # edited layers, for the lamp's light count


@dataclass(frozen=True)
class LayerTemplates:
    """Templates a lamp's own editor changes in groups before they become layers."""

    recipe: str  # names these templates in saved content
    template: Callable[[int, int], dict[str, Any]]  # a preset's fresh content at a light count
    # The layers of edited content, refused when a lamp's light count is given and differs.
    expand: Callable[[Mapping[str, Any], int | None], tuple[LayeredLayerSpec, ...]]


def refit_bloom(layers: Sequence[Layer], lights: int) -> list[Layer]:
    """The last two layers share the lights, or one covers them all."""
    first = _BLOOM_LAYERS - 2
    if len(layers) < _BLOOM_LAYERS:
        return list(layers)
    widths = (lights // 2,) * 2 if layers[first].applied_area else (lights, 1)
    swept = (
        replace(layer, selection=QuantitySelection(width, continuous=True))
        for layer, width in zip(layers[first:_BLOOM_LAYERS], widths, strict=True)
    )
    return [*layers[:first], *swept, *layers[_BLOOM_LAYERS:]]


DEFAULT_BLANK_LAYER = LayeredLayerSpec(
    area=LayeredAreaSpec(0, 10),
    selection=QuantitySelection(1),
    brightness_algorithm=0,
    brightness_gradient=False,
    unknown_type_high=0,
    unknown_type_low=0,
    brightness_blocks=(
        LayeredBrightnessBlock(
            brightest_retention=20,
            change_speed=128,
            darkest_retention=20,
            order=0,
            scope_high=255,
            scope_low=0,
        ),
    ),
    distribution=LayeredDistributionSpec(backwards=False, method=1, unknown_extensions=0),
    colour_speed=128,
    colour_retention=20,
    palette=((255, 0, 0), (0, 0, 255)),
    selected_movement=LayeredMovementSpec(
        direction=0,
        distance=1,
        enabled=False,
        enter_exit=False,
        speed=128,
    ),
    overall_movement=LayeredMovementSpec(
        direction=0,
        distance=1,
        enabled=False,
        enter_exit=False,
        speed=128,
    ),
    priority=0,
    excess=b"",
)

_NO_MOVEMENT = LayeredMovementSpec(0, 0, False, False, 0)


def _brightness(
    brightest: int,
    speed: int,
    darkest: int,
    order: int,
    high: int,
    low: int,
) -> tuple[LayeredBrightnessBlock, ...]:
    return (LayeredBrightnessBlock(brightest, speed, darkest, order, high, low),)


def _layer(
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


def rgbic_layers(lights: int) -> tuple[LayeredPreset, ...]:
    if lights < 1:
        raise ValueError("layered presets need at least one light")
    rainbow = STANDARD_PALETTE.default_colours
    selected_sweep = LayeredMovementSpec(0, 0, False, False, 250)
    meteor = LayeredMovementSpec(0, 1, True, False, 253)
    selection_depth = max(1, lights // 5)
    split_depth = max(1, lights // 2)
    return (
        LayeredPreset(
            501,
            "Brilliant / Colorful",
            "advanced",
            (
                _layer(
                    palette=(rainbow[4],),
                    selection=QuantitySelection(1),
                    brightness_blocks=_brightness(0, 0, 0, 1, 50, 50),
                    colour_speed=250,
                    colour_retention=0,
                    distribution=(False, 2),
                ),
                _layer(
                    palette=rainbow[0::2],
                    selection=RandomSelection(10, 5),
                    brightness_blocks=_brightness(0, 200, 0, 1, 255, 50),
                    colour_speed=250,
                    colour_retention=10,
                    priority=1,
                    distribution=(False, 2),
                ),
                _layer(
                    palette=rainbow[1::2],
                    selection=RandomSelection(30, 10),
                    brightness_blocks=_brightness(0, 200, 0, 1, 255, 50),
                    colour_speed=250,
                    colour_retention=10,
                    priority=2,
                    distribution=(False, 1),
                ),
            ),
        ),
        LayeredPreset(
            502,
            "Colorful Sky",
            "advanced",
            (
                _layer(
                    palette=(rainbow[4],),
                    selection=RandomSelection(15, 1),
                    brightness_blocks=_brightness(50, 200, 50, 1, 255, 0),
                    colour_speed=200,
                    colour_retention=50,
                    priority=1,
                    distribution=(False, 2),
                ),
                _layer(
                    palette=(rainbow[0],),
                    selection=RandomSelection(15, 1),
                    brightness_blocks=_brightness(20, 200, 20, 1, 255, 50),
                    colour_speed=200,
                    colour_retention=50,
                    distribution=(False, 2),
                ),
            ),
        ),
        LayeredPreset(
            503,
            "Meteor",
            "advanced",
            (
                _layer(
                    palette=((0, 170, 255), rainbow[5], (255, 255, 255)),
                    selection=QuantitySelection(10, continuous=True),
                    brightness_blocks=_brightness(0, 0, 0, 2, 255, 10),
                    colour_speed=0,
                    colour_retention=0,
                    distribution=(False, 2),
                    area=(0, 2),
                    brightness_gradient=True,
                    selected_movement=selected_sweep,
                    overall_movement=LayeredMovementSpec(0, 1, True, False, 254),
                ),
            ),
        ),
        LayeredPreset(
            504,
            "Meteor Shower",
            "advanced",
            tuple(
                _layer(
                    palette=palette,
                    selection=QuantitySelection(selection_depth, continuous=True),
                    brightness_blocks=_brightness(0, 0, 0, 2, 255, 10),
                    colour_speed=250,
                    colour_retention=100,
                    distribution=(False, 0),
                    area=(start, 2),
                    brightness_gradient=True,
                    selected_movement=selected_sweep,
                    overall_movement=meteor,
                )
                for start, palette in (
                    (0, (rainbow[0], rainbow[3], rainbow[6])),
                    (4, (rainbow[1], rainbow[4])),
                    (7, (rainbow[2], rainbow[5])),
                )
            ),
        ),
        LayeredPreset(
            505,
            "Shine",
            "advanced",
            (
                _layer(
                    palette=(rainbow[0], (255, 255, 255), rainbow[0], rainbow[3], rainbow[4]),
                    selection=RandomSelection(20, 10),
                    brightness_blocks=_brightness(0, 240, 0, 0, 255, 200),
                    colour_speed=240,
                    colour_retention=0,
                    priority=1,
                    distribution=(False, 1),
                    brightness_gradient=True,
                    selected_movement=LayeredMovementSpec(0, 0, False, False, 255),
                    overall_movement=LayeredMovementSpec(0, 1, True, False, 240),
                ),
                _layer(
                    palette=((0, 0, 0),),
                    selection=QuantitySelection(0, continuous=True),
                    brightness_blocks=_brightness(0, 0, 0, 0, 20, 20),
                    colour_speed=0,
                    colour_retention=50,
                    distribution=(False, 0),
                ),
            ),
        ),
        LayeredPreset(
            506,
            "Bloom DIY",
            "advanced",
            (
                _layer(
                    palette=(rainbow[0], rainbow[2], rainbow[4], rainbow[6]),
                    selection=RandomSelection(15, 5),
                    brightness_blocks=_brightness(50, 255, 50, 2, 255, 0),
                    colour_speed=255,
                    colour_retention=2,
                    distribution=(False, 2),
                    overall_movement=LayeredMovementSpec(2, 1, True, False, 250),
                ),
                _layer(
                    palette=(rainbow[1], rainbow[3], rainbow[5]),
                    selection=RandomSelection(15, 5),
                    brightness_blocks=_brightness(50, 255, 50, 2, 255, 0),
                    colour_speed=255,
                    colour_retention=2,
                    distribution=(False, 2),
                    overall_movement=LayeredMovementSpec(2, 1, True, False, 250),
                ),
                _layer(
                    palette=(rainbow[5], rainbow[1]),
                    selection=QuantitySelection(split_depth, continuous=True),
                    brightness_blocks=_brightness(50, 255, 50, 0, 255, 0),
                    colour_speed=100,
                    colour_retention=0,
                    distribution=(False, 2),
                    area=(0, 5),
                    selected_movement=LayeredMovementSpec(0, 0, True, True, 255),
                ),
                _layer(
                    palette=(rainbow[0], rainbow[4]),
                    selection=QuantitySelection(split_depth, continuous=True),
                    brightness_blocks=_brightness(50, 255, 50, 0, 255, 0),
                    colour_speed=100,
                    colour_retention=0,
                    distribution=(False, 2),
                    area=(5, 5),
                    selected_movement=LayeredMovementSpec(2, 0, True, True, 255),
                ),
            ),
        ),
        LayeredPreset(
            507,
            "Stack",
            "advanced",
            (
                _layer(
                    palette=(rainbow[0], rainbow[3], rainbow[4]),
                    selection=QuantitySelection(1),
                    brightness_blocks=_brightness(0, 0, 0, 0, 100, 100),
                    colour_speed=200,
                    colour_retention=50,
                    priority=1,
                    selected_movement=LayeredMovementSpec(2, 0, True, True, 206),
                ),
                _layer(
                    palette=(rainbow[4], rainbow[0], rainbow[3]),
                    selection=QuantitySelection(1, continuous=True),
                    brightness_blocks=_brightness(0, 0, 0, 0, 100, 100),
                    colour_speed=200,
                    colour_retention=50,
                    selected_movement=LayeredMovementSpec(0, 0, True, True, 255),
                ),
            ),
        ),
    )
