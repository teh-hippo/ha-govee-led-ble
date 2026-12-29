"""The strip's layer templates, starting from its own template bodies."""

from dataclasses import replace
from functools import partial

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..layer_patterns import (
    bloom_layers,
    brilliant_layers,
    edit_bloom,
    edit_brilliant,
    edit_meteor,
    edit_shower,
    edit_sparkle,
    edit_stack,
    edit_starry_sky,
    meteor_layers,
    shower_layers,
    sparkle_layers,
    stack_layers,
    starry_sky_layers,
)
from ..layered_presets import (
    Colours,
    Interval,
    LayeredAreaSpec,
    LayeredBrightnessBlock,
    LayeredLayerSpec,
    LayeredPreset,
    Level,
    TemplateEditor,
)
from ..music import BLUE, GREEN, MUSIC_PALETTE, RED

_DIMMEST_BACKGROUND = 20
_EDIT_BRILLIANT = partial(edit_brilliant, dimmest_background=_DIMMEST_BACKGROUND)
_EDIT_SPARKLE = partial(edit_sparkle, dimmest_background=_DIMMEST_BACKGROUND)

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
    brilliant, brilliant_sharp = _brilliant(gradual=True), _brilliant(gradual=False)

    background = Colours("Background", 1, 1, start=(BLUE,))
    brilliant_settings = (
        Colours("Colours", 4, 8, start=MUSIC_PALETTE),
        background,
        Level("Speed", 1, 255, start=250),
        Interval("Brightness", 0, 255, start=(25, 255)),
    )
    sky_settings = (
        Colours("Colours", 2, 8, start=MUSIC_PALETTE),
        Interval("Star size", 1, max(1, min(25, lights * 4 // 5)), start=(1, max(1, min(25, lights * 2 // 5)))),
        Level("Speed", 150, 255, start=200),
        Level("Brightness", 50, 255, start=255),
    )
    meteor_speed = Level("Speed", 200, 255, start=253)
    meteor_settings = (Colours("Colours", 1, 8, start=MUSIC_PALETTE), meteor_speed)
    shower_settings = (Colours("Colours", 3, 8, start=MUSIC_PALETTE), meteor_speed)
    sparkle_settings = (
        Colours("Colours", 1, 8, start=MUSIC_PALETTE),
        background,
        Level("Speed", 200, 245, start=240),
        Interval("Brightness", 0, 255, start=(0, 255)),
    )
    bloom_settings = (
        Colours("Bloom colours", 2, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", 2, 8, start=sweep),
        Level("Brightness", 50, 255, start=152),
    )
    stack_settings = (
        Colours("Stack colours", 1, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", 1, 8, start=sweep),
        Level("Brightness", 25, 255, start=140),
    )
    return tuple(
        LayeredPreset(
            identifier,
            name,
            "effects",
            editor,
            scene,
            editor_scene_code=STARTED_WHILE_EDITING,
            reply="prefix_status",
        )
        for identifier, scene, name, editor in (
            (20, 501, "Brilliant1", TemplateEditor(brilliant, _EDIT_BRILLIANT, brilliant_settings)),
            (21, 501, "Brilliant2", TemplateEditor(brilliant_sharp, _EDIT_BRILLIANT, brilliant_settings)),
            (22, 502, "Colorful starry sky", TemplateEditor(starry_sky_layers(), edit_starry_sky, sky_settings)),
            (23, 503, "Colorful meteor1", TemplateEditor(meteor, edit_meteor, meteor_settings)),
            (24, 503, "Colorful meteor2", TemplateEditor(meteor_reverse, edit_meteor, meteor_settings)),
            (25, 504, "Colorful meteor shower1", TemplateEditor(shower, edit_shower, shower_settings)),
            (26, 504, "Colorful meteor shower2", TemplateEditor(shower_reverse, edit_shower, shower_settings)),
            (27, 505, "Sparkle", TemplateEditor(_sparkle(), _EDIT_SPARKLE, sparkle_settings)),
            (28, 506, "Bloom1", TemplateEditor(_bloom(bloom, spread=False), edit_bloom, bloom_settings)),
            (29, 506, "Bloom2", TemplateEditor(_bloom(bloom_reverse, spread=False), edit_bloom, bloom_settings)),
            (30, 506, "Bloom3", TemplateEditor(_bloom(bloom_out, spread=True), edit_bloom, bloom_settings)),
            (31, 507, "Stack1", TemplateEditor(stack, edit_stack, stack_settings)),
            (32, 507, "Stack2", TemplateEditor(stack_reverse, edit_stack, stack_settings)),
        )
    )
