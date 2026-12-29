"""Layer patterns shared by independent preset menus; no menu IDs or activation policy."""

from collections.abc import Sequence
from dataclasses import replace

from ..protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .layered_presets import (
    LayeredAreaSpec,
    LayeredBrightnessBlock,
    LayeredDistributionSpec,
    LayeredLayerSpec,
    LayeredMovementSpec,
    brightness_block,
    preset_layer,
)
from .music import BLUE, MUSIC_PALETTE, Rgb

_STILL = LayeredMovementSpec(0, 0, False, False, 0)


def reverse_meteors(layers: tuple[LayeredLayerSpec, ...], starts: tuple[int, ...]) -> tuple[LayeredLayerSpec, ...]:
    """The meteors run the other way, each from its own starting tenth."""
    return tuple(
        replace(
            layer,
            area=replace(layer.area, start_tenths=position),
            brightness_blocks=tuple(replace(block, order=0) for block in layer.brightness_blocks),
            overall_movement=replace(layer.overall_movement, direction=2),
        )
        for layer, position in zip(layers, starts, strict=True)
    )


def meteor_layers() -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    colours = MUSIC_PALETTE
    meteor = preset_layer(
        palette=colours,
        selection=QuantitySelection(10, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, 2, 255, 10),
        colour_speed=0,
        colour_retention=0,
        distribution=(False, 2),
        area=(0, 2),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
        overall_movement=LayeredMovementSpec(0, 1, True, False, 253),
    )
    return (meteor,), reverse_meteors((meteor,), (9,))


def shower_layers(lights: int) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    colours = MUSIC_PALETTE
    shower = tuple(
        preset_layer(
            palette=colours[index::3],
            selection=QuantitySelection(lights // 5, continuous=True),
            brightness_blocks=brightness_block(0, 0, 0, 2, 255, 10),
            colour_speed=250,
            colour_retention=100,
            area=(offset, 2),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
            overall_movement=LayeredMovementSpec(0, 1, True, False, 253),
        )
        for index, offset in enumerate((0, 4, 7))
    )
    return shower, reverse_meteors(shower, (9, 5, 2))


def brilliant_layers(*, gradual: bool) -> tuple[LayeredLayerSpec, ...]:
    """Twinkles over a blue background; gradual keeps half of each colour as the next arrives."""
    layers = (
        preset_layer(
            palette=(BLUE,),
            selection=QuantitySelection(1),
            brightness_blocks=brightness_block(0, 0, 0, 1, 25, 25),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
        ),
        preset_layer(
            palette=MUSIC_PALETTE[::2],
            selection=RandomSelection(10, 5),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 2),
            priority=1,
        ),
        preset_layer(
            palette=MUSIC_PALETTE[1::2],
            selection=RandomSelection(30, 10),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 1),
            priority=2,
        ),
    )
    return tuple(replace(layer, colour_retention=50) for layer in layers) if gradual else layers


def starry_sky_layers() -> tuple[LayeredLayerSpec, ...]:
    """Two sets of stars; the lamp's settings say how large they are."""
    return tuple(
        preset_layer(
            palette=palette,
            selection=RandomSelection(1, 1),
            brightness_blocks=brightness_block(retention, 200, retention, 1, 255, low),
            colour_speed=200,
            colour_retention=50,
            distribution=(False, 2),
            selected_movement=_STILL,
            priority=priority,
        )
        for palette, retention, low, priority in ((MUSIC_PALETTE[::2], 50, 0, 1), (MUSIC_PALETTE[1::2], 20, 50, 0))
    )


def sparkle_layers() -> tuple[LayeredLayerSpec, ...]:
    """Rainbow sparkles sweeping over a dim blue background."""
    return (
        preset_layer(
            palette=MUSIC_PALETTE,
            selection=RandomSelection(20, 10),
            brightness_blocks=brightness_block(0, 240, 0, 0, 255, 0),
            colour_speed=240,
            colour_retention=0,
            distribution=(False, 1),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 240),
            overall_movement=LayeredMovementSpec(0, 1, True, False, 240),
            priority=1,
        ),
        preset_layer(
            palette=(BLUE,),
            selection=QuantitySelection(0, continuous=True),
            brightness_blocks=brightness_block(0, 0, 0, 0, 20, 20),
            colour_speed=0,
            colour_retention=50,
        ),
    )


def bloom_layers(lights: int, *, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    colours = MUSIC_PALETTE
    bloom_twinkles = tuple(
        preset_layer(
            palette=colours[index::2],
            selection=RandomSelection(15, 5),
            brightness_blocks=brightness_block(50, 255, 50, 2, 255, 0),
            colour_speed=255,
            colour_retention=2,
            distribution=(False, 2),
            overall_movement=LayeredMovementSpec(2, 1, True, False, 250),
        )
        for index in (0, 1)
    )
    bloom_sweep = tuple(
        preset_layer(
            palette=palette,
            selection=QuantitySelection(width, continuous=True),
            brightness_blocks=brightness_block(50, 255, 50, 0, 255, 0),
            colour_speed=100,
            colour_retention=0,
            distribution=(False, 2),
            selected_movement=LayeredMovementSpec(direction, 0, True, True, 255),
            overall_movement=_STILL,
            priority=priority,
        )
        for palette, width, direction, priority in ((sweep, lights, 0, 1), (((0, 0, 0),), 1, 0, 0))
    )
    bloom_out = tuple(
        replace(
            layer,
            palette=sweep[index::2],
            area=LayeredAreaSpec(index * 5, 5),
            selection=QuantitySelection(lights // 2, continuous=True),
            selected_movement=replace(layer.selected_movement, direction=index * 2),
            priority=0,
        )
        for index, layer in enumerate(bloom_sweep)
    )
    bloom_reverse = tuple(
        replace(layer, selected_movement=replace(layer.selected_movement, direction=2)) for layer in bloom_sweep
    )
    return (*bloom_twinkles, *bloom_sweep), (*bloom_twinkles, *bloom_reverse), (*bloom_twinkles, *bloom_out)


def stack_layers(*, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    stack = tuple(
        preset_layer(
            palette=palette,
            selection=QuantitySelection(1, continuous=continuous),
            brightness_blocks=brightness_block(0, 0, 0, 0, 140, 140),
            colour_speed=200,
            colour_retention=50,
            selected_movement=LayeredMovementSpec(direction, 0, True, True, speed),
            priority=priority,
        )
        for palette, continuous, direction, speed, priority in (
            (MUSIC_PALETTE, False, 2, 206, 1),
            (sweep, True, 0, 255, 0),
        )
    )
    return stack, _reverse_stack(stack)


def _reverse_stack(stack: tuple[LayeredLayerSpec, ...]) -> tuple[LayeredLayerSpec, ...]:
    return tuple(
        replace(
            layer,
            selected_movement=replace(layer.selected_movement, direction=2 - layer.selected_movement.direction),
        )
        for layer in stack
    )


def _selected_speed(layer: LayeredLayerSpec, speed: int) -> LayeredLayerSpec:
    return replace(layer, selected_movement=replace(layer.selected_movement, speed=speed))


def overall_speed(layer: LayeredLayerSpec, speed: int) -> LayeredLayerSpec:
    return replace(layer, overall_movement=replace(layer.overall_movement, speed=speed))


def changing(layer: LayeredLayerSpec, speed: int) -> LayeredLayerSpec:
    """The layer changes colour and brightness at one speed."""
    return replace(_blocks(layer, change_speed=speed), colour_speed=speed)


def _blocks(layer: LayeredLayerSpec, **changes: int) -> LayeredLayerSpec:
    return replace(layer, brightness_blocks=tuple(replace(block, **changes) for block in layer.brightness_blocks))


def _lit(layer: LayeredLayerSpec, brightness: tuple[int, int]) -> LayeredLayerSpec:
    low, high = brightness
    return _blocks(layer, scope_low=low, scope_high=high)


def _background(
    layer: LayeredLayerSpec, colour: tuple[Rgb, ...], brightness: tuple[int, int], dimmest: int
) -> LayeredLayerSpec:
    """A background is as bright as the dimmest part of the pattern over it, within the lamp's limit."""
    level = max(dimmest, brightness[0])
    return replace(_lit(layer, (level, level)), palette=colour)


def halves(colours: tuple[Rgb, ...]) -> tuple[tuple[Rgb, ...], tuple[Rgb, ...]]:
    return colours[0::2], colours[1::2]


def coloured(layers: Sequence[LayeredLayerSpec], palettes: Sequence[tuple[Rgb, ...]]) -> list[LayeredLayerSpec]:
    return [replace(layer, palette=palette) for layer, palette in zip(layers, palettes, strict=True)]


def edit_brilliant(
    layers: tuple[LayeredLayerSpec, ...],
    colours: tuple[Rgb, ...],
    background: tuple[Rgb, ...],
    speed: int,
    brightness: tuple[int, int],
    *,
    dimmest_background: int,
) -> tuple[LayeredLayerSpec, ...]:
    """The two sets of twinkles share the colours, speed and brightness."""
    twinkles = coloured(layers[1:], halves(colours))
    return (
        _background(layers[0], background, brightness, dimmest_background),
        *(replace(_lit(layer, brightness), colour_speed=speed) for layer in twinkles),
    )


def edit_starry_sky(
    layers: tuple[LayeredLayerSpec, ...],
    colours: tuple[Rgb, ...],
    stars: tuple[int, int],
    speed: int,
    brightness: int,
) -> tuple[LayeredLayerSpec, ...]:
    """The two sets of stars share the colours, sizes, speed and peak brightness."""
    smallest, largest = stars
    return tuple(
        replace(_blocks(changing(layer, speed), scope_high=brightness), selection=RandomSelection(largest, smallest))
        for layer in coloured(layers, halves(colours))
    )


def edit_meteor(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], speed: int
) -> tuple[LayeredLayerSpec, ...]:
    return tuple(replace(overall_speed(layer, speed), palette=colours) for layer in layers)


def edit_shower(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], speed: int
) -> tuple[LayeredLayerSpec, ...]:
    """The colours are dealt across the meteors in turn."""
    palettes = tuple(colours[index :: len(layers)] for index in range(len(layers)))
    return tuple(overall_speed(layer, speed) for layer in coloured(layers, palettes))


def edit_sparkle(
    layers: tuple[LayeredLayerSpec, ...],
    colours: tuple[Rgb, ...],
    background: tuple[Rgb, ...],
    speed: int,
    brightness: tuple[int, int],
    *,
    dimmest_background: int,
) -> tuple[LayeredLayerSpec, ...]:
    sparkles, behind = layers
    sparkles = _lit(_selected_speed(changing(sparkles, speed), speed), brightness)
    return replace(sparkles, palette=colours), _background(behind, background, brightness, dimmest_background)


def edit_bloom(
    layers: tuple[LayeredLayerSpec, ...], blooms: tuple[Rgb, ...], moving: tuple[Rgb, ...], brightness: int
) -> tuple[LayeredLayerSpec, ...]:
    """Two sweeps that each cover half the lights share the moving colours; otherwise the first takes them all."""
    sweeps = layers[2:]
    dealt = halves(moving) if sweeps[0].area.width_tenths else (moving, sweeps[1].palette)
    return tuple(_blocks(layer, scope_high=brightness) for layer in coloured(layers, (*halves(blooms), *dealt)))


def edit_stack(
    layers: tuple[LayeredLayerSpec, ...], stack: tuple[Rgb, ...], moving: tuple[Rgb, ...], brightness: int
) -> tuple[LayeredLayerSpec, ...]:
    return tuple(_lit(layer, (brightness, brightness)) for layer in coloured(layers, (stack, moving)))


_BULB_STILL = LayeredMovementSpec(0, 0, False, False, 128)
_ALL = QuantitySelection(1)
BULB_RIBBON = (
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=True,
        brightness_blocks=(LayeredBrightnessBlock(0, 202, 0, 0, 255, 25),) * 2,
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 2),
        overall_movement=replace(_BULB_STILL, speed=0),
        palette=MUSIC_PALETTE,
        priority=4,
        selected_movement=_BULB_STILL,
        selection=RandomSelection(10, 5),
    ),
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=False,
        brightness_blocks=(LayeredBrightnessBlock(20, 202, 20, 0, 196, 116),),
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 0),
        overall_movement=_BULB_STILL,
        palette=MUSIC_PALETTE,
        priority=1,
        selected_movement=_BULB_STILL,
        selection=_ALL,
    ),
)


def edit_spin(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], speed: int
) -> tuple[LayeredLayerSpec, ...]:
    """Every layer moves at the same speed."""
    return tuple(replace(_selected_speed(layer, speed), palette=colours) for layer in layers)


def edit_ribbon(
    layers: tuple[LayeredLayerSpec, ...], colours: tuple[Rgb, ...], speed: int
) -> tuple[LayeredLayerSpec, ...]:
    """Every layer changes colour and brightness at the same speed."""
    return tuple(replace(changing(layer, speed), palette=colours) for layer in layers)


def bulb_spin_layers(directions: tuple[int, ...], *, brightness_order: int) -> tuple[LayeredLayerSpec, ...]:
    size = len(directions)
    return tuple(
        LayeredLayerSpec(
            area=LayeredAreaSpec(index * 2, 2),
            brightness_gradient=True,
            brightness_blocks=(LayeredBrightnessBlock(10, 128, 10, brightness_order, 255, scope),),
            colour_retention=20,
            colour_speed=speed,
            distribution=LayeredDistributionSpec(False, 0),
            overall_movement=_BULB_STILL,
            palette=MUSIC_PALETTE,
            priority=0,
            selected_movement=LayeredMovementSpec(direction, 0, True, True, 248),
            selection=_ALL,
        )
        for index, (scope, speed, direction) in enumerate(
            zip(
                (126, 24, 25, 25, 25)[:size],
                (243, 243, 242, 243, 243)[:size],
                directions,
                strict=True,
            )
        )
    )
