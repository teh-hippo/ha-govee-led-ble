"""What a template's editor does to its layers, and the reversals some templates share."""

from collections.abc import Sequence
from dataclasses import replace

from ..protocol.writers.effect_bodies import RandomSelection
from .layered_presets import LayeredLayerSpec
from .music import Rgb


def reverse_meteors(
    layers: tuple[LayeredLayerSpec, ...], starts: tuple[int, ...], *, order: int, direction: int
) -> tuple[LayeredLayerSpec, ...]:
    """The meteors run the other way, each from its own starting tenth."""
    return tuple(
        replace(
            layer,
            area=replace(layer.area, start_tenths=position),
            brightness_blocks=tuple(replace(block, order=order) for block in layer.brightness_blocks),
            overall_movement=replace(layer.overall_movement, direction=direction),
        )
        for layer, position in zip(layers, starts, strict=True)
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
