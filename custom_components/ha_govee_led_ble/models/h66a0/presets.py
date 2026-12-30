"""The strip's layer templates and what their editors change."""

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..layer_patterns import edit_bloom, edit_meteor, edit_shower, edit_stack
from ..layered_presets import (
    Colours,
    LayeredLayerSpec,
    LayeredMovementSpec,
    LayeredPreset,
    Level,
    TemplateEditor,
    brightness_block,
    preset_layer,
)
from ..music import (
    BLUE,
    GREEN,
    RED,
    Rgb,
)
from .music import MUSIC_PALETTE

STARTED_WHILE_EDITING = 2002
_MAX_SELECTION_WIDTH = 0xFFFF


_STILL = LayeredMovementSpec(0, 0, False, False, 0)


def _meteor(*, start: int, order: int, direction: int) -> LayeredLayerSpec:
    return preset_layer(
        palette=MUSIC_PALETTE,
        selection=QuantitySelection(10, continuous=True),
        brightness_blocks=brightness_block(0, 0, 0, order, 255, 10),
        colour_speed=0,
        colour_retention=0,
        priority=0,
        distribution=(False, 2),
        area=(start, 2),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
        overall_movement=LayeredMovementSpec(direction, 1, True, False, 253),
        brightness_algorithm=0,
    )


def _meteors() -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    """One meteor, then the same one running the other way."""
    return (_meteor(start=0, order=2, direction=0),), (_meteor(start=9, order=0, direction=2),)


def _shower(lights: int, *, starts: tuple[int, int, int], order: int, direction: int) -> tuple[LayeredLayerSpec, ...]:
    """Three meteors, with the colours dealt across them."""
    return tuple(
        preset_layer(
            palette=MUSIC_PALETTE[index::3],
            selection=QuantitySelection(lights // 5, continuous=True),
            brightness_blocks=brightness_block(0, 0, 0, order, 255, 10),
            colour_speed=250,
            colour_retention=100,
            priority=0,
            distribution=(False, 0),
            area=(start, 2),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
            overall_movement=LayeredMovementSpec(direction, 1, True, False, 253),
            brightness_algorithm=0,
        )
        for index, start in enumerate(starts)
    )


def _showers(lights: int) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    return (
        _shower(lights, starts=(0, 4, 7), order=2, direction=0),
        _shower(lights, starts=(9, 5, 2), order=0, direction=2),
    )


def _twinkle(palette: tuple[Rgb, ...]) -> LayeredLayerSpec:
    return preset_layer(
        palette=palette,
        selection=RandomSelection(15, 5),
        brightness_blocks=brightness_block(50, 255, 50, 2, 255, 0),
        colour_speed=255,
        colour_retention=2,
        priority=0,
        distribution=(False, 2),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=LayeredMovementSpec(2, 1, True, False, 250),
        brightness_algorithm=0,
    )


def _sweep(
    palette: tuple[Rgb, ...], width: int, *, area: tuple[int, int], direction: int, priority: int
) -> LayeredLayerSpec:
    return preset_layer(
        palette=palette,
        selection=QuantitySelection(width, continuous=True),
        brightness_blocks=brightness_block(50, 255, 50, 0, 255, 0),
        colour_speed=100,
        colour_retention=0,
        priority=priority,
        distribution=(False, 2),
        area=area,
        brightness_gradient=False,
        selected_movement=LayeredMovementSpec(direction, 0, True, True, 255),
        overall_movement=_STILL,
        brightness_algorithm=0,
    )


def _blooms(lights: int, *, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    """A sweep over twinkles, the same sweep reversed, and two sweeps spreading outwards."""
    twinkles = tuple(_twinkle(MUSIC_PALETTE[index::2]) for index in (0, 1))
    forward, backward = (
        (
            *twinkles,
            _sweep(sweep, lights, area=(0, 0), direction=direction, priority=1),
            _sweep(((0, 0, 0),), 1, area=(0, 0), direction=direction, priority=0),
        )
        for direction in (0, 2)
    )
    outwards = tuple(
        _sweep(sweep[index::2], lights // 2, area=(index * 5, 5), direction=index * 2, priority=0) for index in (0, 1)
    )
    return forward, backward, (*twinkles, *outwards)


def _stack(sweep: tuple[Rgb, ...], *, directions: tuple[int, int]) -> tuple[LayeredLayerSpec, ...]:
    return tuple(
        preset_layer(
            palette=palette,
            selection=QuantitySelection(1, continuous=continuous),
            brightness_blocks=brightness_block(0, 0, 0, 0, 140, 140),
            colour_speed=200,
            colour_retention=50,
            priority=priority,
            distribution=(False, 0),
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=LayeredMovementSpec(direction, 0, True, True, speed),
            overall_movement=_STILL,
            brightness_algorithm=0,
        )
        for (palette, continuous, speed, priority), direction in zip(
            ((MUSIC_PALETTE, False, 206, 1), (sweep, True, 255, 0)), directions, strict=True
        )
    )


def _stacks(*, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    return _stack(sweep, directions=(2, 0)), _stack(sweep, directions=(0, 2))


def layers(lights: int) -> tuple[LayeredPreset, ...]:
    if type(lights) is not int or not 1 <= lights <= _MAX_SELECTION_WIDTH:
        raise ValueError("template geometry needs a positive two-byte IC count")
    meteor, meteor_reverse = _meteors()
    shower, shower_reverse = _showers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = _blooms(lights, sweep=sweep)
    stack, stack_reverse = _stacks(sweep=sweep)

    meteor_speed = Level("Speed", "Speed", 200, 255, start=253)
    meteor_settings = (Colours("Colours", "Colours", 1, 8, start=MUSIC_PALETTE), meteor_speed)
    shower_settings = (Colours("Colours", "Colours", 3, 8, start=MUSIC_PALETTE), meteor_speed)
    bloom_settings = (
        Colours("Bloom colours", "Bloom color", 2, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", "Moving color", 2, 8, start=sweep),
        Level("Brightness", "Relative brightness", 50, 255, start=255),
    )
    stack_settings = (
        Colours("Stack colours", "Stack colors", 1, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", "Moving color", 1, 8, start=sweep),
        Level("Brightness", "Relative brightness", 25, 255, start=140),
    )
    return tuple(
        LayeredPreset(identifier, name, "advanced", editor, scene, editor_scene_code=STARTED_WHILE_EDITING)
        for identifier, scene, name, editor in (
            (17, 503, "Colorful meteor1", TemplateEditor(meteor, edit_meteor, meteor_settings)),
            (18, 503, "Colorful meteor2", TemplateEditor(meteor_reverse, edit_meteor, meteor_settings)),
            (19, 504, "Colorful meteor shower1", TemplateEditor(shower, edit_shower, shower_settings)),
            (20, 504, "Colorful meteor shower2", TemplateEditor(shower_reverse, edit_shower, shower_settings)),
            (21, 506, "Bloom1", TemplateEditor(bloom, edit_bloom, bloom_settings)),
            (22, 506, "Bloom2", TemplateEditor(bloom_reverse, edit_bloom, bloom_settings)),
            (23, 506, "Bloom3", TemplateEditor(bloom_out, edit_bloom, bloom_settings)),
            (24, 507, "Stack1", TemplateEditor(stack, edit_stack, stack_settings)),
            (25, 507, "Stack2", TemplateEditor(stack_reverse, edit_stack, stack_settings)),
        )
    )
