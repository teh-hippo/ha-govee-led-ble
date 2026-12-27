"""Family-specific layered effect presets."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from ..protocol.writers.effect_bodies import Layer, LayerSelection, QuantitySelection
from .editing import EffectError, integer, rgb
from .music import MUSIC_PALETTE_MAX, Rgb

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
    category: Literal["effects", "advanced"]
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


@dataclass(frozen=True)
class SharedLook:
    """A preset whose editor sets one colour list and one speed on every layer."""

    preset: LayeredPreset
    speeds: tuple[int, int, int]  # lowest, highest and starting speed
    speed: Callable[[LayeredLayerSpec, int], LayeredLayerSpec]


def shared_look_templates(recipe: str, looks: Sequence[SharedLook]) -> LayerTemplates:
    """Templates whose editor gives every layer of a preset the same colours and speed."""
    by_id = {look.preset.preset_id: look for look in looks}

    def template(preset_id: int, _lights: int) -> dict[str, Any]:
        look = by_id[preset_id]
        lowest, highest, start = look.speeds
        return {
            "kind": "layered",
            "preset_id": preset_id,
            "layers": [],
            "grouped": {
                "recipe": recipe,
                "value": start,
                "palettes": [[list(colour) for colour in look.preset.layers[0].palette]],
            },
            "editor": {"groups": [("Colours", 1)], "control": "Speed", "minimum": lowest, "maximum": highest},
        }

    def expand(content: Mapping[str, Any], _installed: int | None) -> tuple[LayeredLayerSpec, ...]:
        look = by_id.get(integer(content, "preset_id", min(by_id), max(by_id)))
        if look is None:
            raise EffectError("no template has this preset")
        draft = content["grouped"]
        lowest, highest, _ = look.speeds
        value = integer(draft, "value", lowest, highest)
        palettes = draft.get("palettes")
        if not isinstance(palettes, list) or len(palettes) != 1:
            raise EffectError("expected one template colour group")
        palette = palettes[0]
        if not isinstance(palette, list) or not 1 <= len(palette) <= MUSIC_PALETTE_MAX:
            raise EffectError(f"Colours needs 1 to {MUSIC_PALETTE_MAX} colours")
        colours = tuple(rgb(colour, "Colours") for colour in palette)
        return tuple(replace(look.speed(layer, value), palette=colours) for layer in look.preset.layers)

    return LayerTemplates(recipe, template, expand)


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
