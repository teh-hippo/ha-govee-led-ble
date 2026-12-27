"""Layer patterns shared by independent preset menus; no menu IDs or activation policy."""

from dataclasses import replace

from ..protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .layered_presets import (
    LayeredAreaSpec,
    LayeredBrightnessBlock,
    LayeredDistributionSpec,
    LayeredLayerSpec,
    LayeredMovementSpec,
    LayeredPreset,
    _brightness,
    _layer,
    refit_bloom,
    rgbic_layers,
)
from .music import BLUE, MUSIC_PALETTE, Rgb

_STILL = LayeredMovementSpec(0, 0, False, False, 0)


def _reverse_meteors(layers: tuple[LayeredLayerSpec, ...], starts: tuple[int, ...]) -> tuple[LayeredLayerSpec, ...]:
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
    meteor = _layer(
        palette=colours,
        selection=QuantitySelection(10, continuous=True),
        brightness_blocks=_brightness(0, 0, 0, 2, 255, 10),
        colour_speed=0,
        colour_retention=0,
        distribution=(False, 2),
        area=(0, 2),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
        overall_movement=LayeredMovementSpec(0, 1, True, False, 253),
    )
    return (meteor,), _reverse_meteors((meteor,), (9,))


def shower_layers(lights: int) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    colours = MUSIC_PALETTE
    shower = tuple(
        _layer(
            palette=colours[index::3],
            selection=QuantitySelection(lights // 5, continuous=True),
            brightness_blocks=_brightness(0, 0, 0, 2, 255, 10),
            colour_speed=250,
            colour_retention=100,
            area=(offset, 2),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
            overall_movement=LayeredMovementSpec(0, 1, True, False, 253),
        )
        for index, offset in enumerate((0, 4, 7))
    )
    return shower, _reverse_meteors(shower, (9, 5, 2))


def brilliant_layers(*, gradual: bool) -> tuple[LayeredLayerSpec, ...]:
    """Twinkles over a blue background; gradual keeps half of each colour as the next arrives."""
    layers = (
        _layer(
            palette=(BLUE,),
            selection=QuantitySelection(1),
            brightness_blocks=_brightness(0, 0, 0, 1, 25, 25),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
        ),
        _layer(
            palette=MUSIC_PALETTE[::2],
            selection=RandomSelection(10, 5),
            brightness_blocks=_brightness(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 2),
            priority=1,
        ),
        _layer(
            palette=MUSIC_PALETTE[1::2],
            selection=RandomSelection(30, 10),
            brightness_blocks=_brightness(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 1),
            priority=2,
        ),
    )
    return tuple(replace(layer, colour_retention=50) for layer in layers) if gradual else layers


def starry_sky_layers(lights: int) -> tuple[LayeredLayerSpec, ...]:
    """Two sets of stars, up to two in five lights each."""
    star_max = max(1, min(25, lights * 2 // 5))
    return tuple(
        _layer(
            palette=palette,
            selection=RandomSelection(star_max, 1),
            brightness_blocks=_brightness(retention, 200, retention, 1, 255, low),
            colour_speed=200,
            colour_retention=50,
            distribution=(False, 2),
            selected_movement=LayeredMovementSpec(0, 0, False, False, 0),
            priority=priority,
        )
        for palette, retention, low, priority in ((MUSIC_PALETTE[::2], 50, 0, 1), (MUSIC_PALETTE[1::2], 20, 50, 0))
    )


def sparkle_layers() -> tuple[LayeredLayerSpec, ...]:
    """Rainbow sparkles sweeping over a dim blue background."""
    return (
        _layer(
            palette=MUSIC_PALETTE,
            selection=RandomSelection(20, 10),
            brightness_blocks=_brightness(0, 240, 0, 0, 255, 0),
            colour_speed=240,
            colour_retention=0,
            distribution=(False, 1),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 240),
            overall_movement=LayeredMovementSpec(0, 1, True, False, 240),
            priority=1,
        ),
        _layer(
            palette=(BLUE,),
            selection=QuantitySelection(0, continuous=True),
            brightness_blocks=_brightness(0, 0, 0, 0, 20, 20),
            colour_speed=0,
            colour_retention=50,
        ),
    )


def bloom_layers(lights: int, *, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    colours = MUSIC_PALETTE
    bloom_twinkles = tuple(
        _layer(
            palette=colours[index::2],
            selection=RandomSelection(15, 5),
            brightness_blocks=_brightness(50, 255, 50, 2, 255, 0),
            colour_speed=255,
            colour_retention=2,
            distribution=(False, 2),
            overall_movement=LayeredMovementSpec(2, 1, True, False, 250),
        )
        for index in (0, 1)
    )
    bloom_sweep = tuple(
        _layer(
            palette=palette,
            selection=QuantitySelection(width, continuous=True),
            brightness_blocks=_brightness(50, 255, 50, 0, 255, 0),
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
        _layer(
            palette=palette,
            selection=QuantitySelection(1, continuous=continuous),
            brightness_blocks=_brightness(0, 0, 0, 0, 140, 140),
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


def rgbic_layers_with_variants(lights: int) -> tuple[LayeredPreset, ...]:
    brilliant, sky, meteor, shower, shine, bloom, stack = rgbic_layers(lights)
    forward, reverse, _ = bloom_layers(lights, sweep=MUSIC_PALETTE)
    gradual = tuple(replace(layer, colour_retention=50) for layer in brilliant.layers)
    return (
        LayeredPreset(5011, "Brilliant / Colorful (gradual)", "advanced", gradual, scene_code=501),
        brilliant,
        sky,
        meteor,
        LayeredPreset(5032, "Meteor (reverse)", "advanced", _reverse_meteors(meteor.layers, (9,)), scene_code=503),
        shower,
        LayeredPreset(
            5042, "Meteor Shower (reverse)", "advanced", _reverse_meteors(shower.layers, (9, 5, 2)), scene_code=504
        ),
        shine,
        LayeredPreset(
            5061, "Bloom DIY (forward)", "advanced", bloom.layers[:2] + forward[2:], scene_code=506, refit=refit_bloom
        ),
        LayeredPreset(
            5062, "Bloom DIY (reverse)", "advanced", bloom.layers[:2] + reverse[2:], scene_code=506, refit=refit_bloom
        ),
        bloom,
        stack,
        LayeredPreset(5072, "Stack (reverse)", "advanced", _reverse_stack(stack.layers), scene_code=507),
    )


_SPIN_PALETTE = ((255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255), (139, 0, 255))
_BULB_STILL = LayeredMovementSpec(0, 0, False, False, 128)
_ALL = QuantitySelection(1)
_RIBBON_COLOURS = ((255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255))
BULB_RIBBON = (
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=True,
        brightness_blocks=(LayeredBrightnessBlock(0, 202, 0, 0, 255, 25),) * 2,
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 2),
        overall_movement=replace(_BULB_STILL, speed=0),
        palette=((255, 56, 0), *_RIBBON_COLOURS),
        priority=4,
        selected_movement=_BULB_STILL,
        selection=RandomSelection(10, 5),
    ),
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=True,
        brightness_blocks=(LayeredBrightnessBlock(20, 202, 20, 0, 196, 116),),
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 0),
        overall_movement=_BULB_STILL,
        palette=((255, 15, 7), *_RIBBON_COLOURS),
        priority=1,
        selected_movement=_BULB_STILL,
        selection=_ALL,
    ),
)


def bulb_spin_layers(directions: tuple[int, ...], *, brightness_order: int = 3) -> tuple[LayeredLayerSpec, ...]:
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
            palette=_SPIN_PALETTE,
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
