"""The strip's layer templates, starting from its own template bodies."""

from dataclasses import replace

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..layer_patterns import (
    bloom_layers,
    brilliant_layers,
    meteor_layers,
    shower_layers,
    sparkle_layers,
    stack_layers,
    starry_sky_layers,
)
from ..layered_presets import LayeredAreaSpec, LayeredBrightnessBlock, LayeredLayerSpec, LayeredPreset, refit_bloom
from ..music import BLUE, GREEN, RED

STARTED_WHILE_EDITING = 2002


def _settled(layer: LayeredLayerSpec) -> LayeredLayerSpec:
    """A layer whose whole-strip movement stays in place."""
    return replace(layer, overall_movement=replace(layer.overall_movement, distance=0))


def _blocks(layer: LayeredLayerSpec, **changes: int) -> tuple[LayeredBrightnessBlock, ...]:
    return tuple(replace(block, **changes) for block in layer.brightness_blocks)


def _brilliant(*, gradual: bool) -> tuple[LayeredLayerSpec, ...]:
    background, first, second = brilliant_layers(gradual=gradual)
    if gradual:
        return (
            background,
            replace(first, selection=RandomSelection(6, 3)),
            replace(second, selection=RandomSelection(5, 5)),
        )
    return (
        replace(background, colour_retention=50),
        replace(
            first,
            selection=RandomSelection(4, 3),
            distribution=replace(first.distribution, method=3),
            colour_retention=50,
        ),
        replace(second, selection=RandomSelection(3, 3), colour_retention=50),
    )


def _meteors() -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    (meteor,), (meteor_reverse,) = meteor_layers()
    return (
        (
            replace(
                _settled(meteor),
                area=LayeredAreaSpec(0, 3),
                selection=QuantitySelection(3),
                brightness_blocks=_blocks(meteor, scope_low=52),
                distribution=replace(meteor.distribution, backwards=True),
                colour_speed=125,
            ),
        ),
        (
            replace(
                _settled(meteor_reverse),
                area=LayeredAreaSpec(9, 3),
                selection=QuantitySelection(3),
                brightness_blocks=_blocks(meteor_reverse, scope_low=51),
                colour_speed=125,
            ),
        ),
    )


def _sparkle() -> tuple[LayeredLayerSpec, ...]:
    sparkles, background = sparkle_layers()
    return replace(_settled(sparkles), selection=RandomSelection(7, 6)), replace(
        background, selection=QuantitySelection(1)
    )


def _bloom(layers: tuple[LayeredLayerSpec, ...], *, spread: bool) -> tuple[LayeredLayerSpec, ...]:
    """Bloom keeps the strip's dimmer peaks, smaller twinkles and sweep speeds; spreading sweeps keep their priority."""
    twinkles = tuple(
        replace(
            _settled(layer),
            selection=RandomSelection(width, width),
            brightness_blocks=_blocks(layer, scope_high=152, change_speed=250),
        )
        for layer, width in zip(layers[:2], (4, 3), strict=True)
    )
    timings = ((250, 255), (250, 255)) if spread else ((253, 255), (254, 246))
    sweeps = tuple(
        replace(
            layer,
            brightness_blocks=_blocks(layer, scope_high=152, change_speed=change_speed),
            selected_movement=replace(layer.selected_movement, speed=speed),
            priority=1 if spread else layer.priority,
        )
        for layer, (speed, change_speed) in zip(layers[2:], timings, strict=True)
    )
    return (*twinkles, *sweeps)


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    meteor, meteor_reverse = _meteors()
    shower, shower_reverse = shower_layers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = bloom_layers(lights, sweep=sweep)
    stack, stack_reverse = stack_layers(sweep=sweep)
    return tuple(
        LayeredPreset(
            identifier,
            name,
            "effects",
            layers,
            scene,
            editor_scene_code=STARTED_WHILE_EDITING,
            reply="prefix_status",
            refit=refit,
        )
        for identifier, scene, name, layers, refit in (
            (20, 501, "Brilliant1", _brilliant(gradual=True), None),
            (21, 501, "Brilliant2", _brilliant(gradual=False), None),
            (22, 502, "Colorful starry sky", starry_sky_layers(lights, most_stars=25), None),
            (23, 503, "Colorful meteor1", meteor, None),
            (24, 503, "Colorful meteor2", meteor_reverse, None),
            (25, 504, "Colorful meteor shower1", shower, None),
            (26, 504, "Colorful meteor shower2", shower_reverse, None),
            (27, 505, "Sparkle", _sparkle(), None),
            (28, 506, "Bloom1", _bloom(bloom, spread=False), refit_bloom),
            (29, 506, "Bloom2", _bloom(bloom_reverse, spread=False), refit_bloom),
            (30, 506, "Bloom3", _bloom(bloom_out, spread=True), refit_bloom),
            (31, 507, "Stack1", stack, None),
            (32, 507, "Stack2", stack_reverse, None),
        )
    )
