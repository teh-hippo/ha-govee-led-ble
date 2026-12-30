"""The strip's layer templates, starting from its own template bodies."""

from functools import partial

from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from ..layer_patterns import (
    edit_bloom,
    edit_brilliant,
    edit_meteor,
    edit_shower,
    edit_sparkle,
    edit_stack,
    edit_starry_sky,
)
from ..layered_presets import (
    Colours,
    Interval,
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

_DIMMEST_BACKGROUND = 20
_EDIT_BRILLIANT = partial(edit_brilliant, dimmest_background=_DIMMEST_BACKGROUND)
_EDIT_SPARKLE = partial(edit_sparkle, dimmest_background=_DIMMEST_BACKGROUND)

STARTED_WHILE_EDITING = 2002


_STILL = LayeredMovementSpec(0, 0, False, False, 0)


def _brilliant(*, gradual: bool) -> tuple[LayeredLayerSpec, ...]:
    """Twinkles over a blue background."""
    (first, method), (second, other_method) = (
        ((RandomSelection(6, 3), 2), (RandomSelection(5, 5), 1))
        if gradual
        else ((RandomSelection(4, 3), 3), (RandomSelection(3, 3), 1))
    )
    background = preset_layer(
        palette=(BLUE,),
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
        brightness_blocks=brightness_block(0, 0, 0, 1, 25, 25),
        colour_speed=250,
        colour_retention=50,
        priority=0,
        distribution=(False, 2),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
    )
    twinkles = (
        preset_layer(
            palette=palette,
            selection=selection,
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=50,
            priority=priority,
            distribution=(False, method),
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=_STILL,
            overall_movement=_STILL,
            brightness_algorithm=0,
        )
        for palette, selection, method, priority in (
            (MUSIC_PALETTE[::2], first, method, 1),
            (MUSIC_PALETTE[1::2], second, other_method, 2),
        )
    )
    return (background, *twinkles)


def _starry_sky() -> tuple[LayeredLayerSpec, ...]:
    """Two sets of stars; the settings say how large they are."""
    return tuple(
        preset_layer(
            palette=palette,
            selection=RandomSelection(1, 1),
            brightness_blocks=brightness_block(retention, 200, retention, 1, 255, low),
            colour_speed=200,
            colour_retention=50,
            priority=priority,
            distribution=(False, 2),
            area=(0, 0),
            brightness_gradient=False,
            selected_movement=_STILL,
            overall_movement=_STILL,
            brightness_algorithm=0,
        )
        for palette, retention, low, priority in ((MUSIC_PALETTE[::2], 50, 0, 1), (MUSIC_PALETTE[1::2], 20, 50, 0))
    )


def _meteor(*, start: int, order: int, direction: int, scope: int, backwards: bool) -> LayeredLayerSpec:
    return preset_layer(
        palette=MUSIC_PALETTE,
        selection=QuantitySelection(
            3,
            continuous=False,
        ),
        brightness_blocks=brightness_block(0, 0, 0, order, 255, scope),
        colour_speed=125,
        colour_retention=0,
        priority=0,
        distribution=(backwards, 2),
        area=(start, 3),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 250),
        overall_movement=LayeredMovementSpec(direction, 0, True, False, 253),
        brightness_algorithm=0,
    )


def _meteors() -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    """One meteor, then the same one running the other way."""
    return (
        (_meteor(start=0, order=2, direction=0, scope=52, backwards=True),),
        (_meteor(start=9, order=0, direction=2, scope=51, backwards=False),),
    )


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


def _sparkle() -> tuple[LayeredLayerSpec, ...]:
    """Rainbow sparkles sweeping over a dim blue background."""
    sparkles = preset_layer(
        palette=MUSIC_PALETTE,
        selection=RandomSelection(7, 6),
        brightness_blocks=brightness_block(0, 240, 0, 0, 255, 0),
        colour_speed=240,
        colour_retention=0,
        priority=1,
        distribution=(False, 1),
        area=(0, 0),
        brightness_gradient=True,
        selected_movement=LayeredMovementSpec(0, 0, False, False, 240),
        overall_movement=LayeredMovementSpec(0, 0, True, False, 240),
        brightness_algorithm=0,
    )
    background = preset_layer(
        palette=(BLUE,),
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
        brightness_blocks=brightness_block(0, 0, 0, 0, 20, 20),
        colour_speed=0,
        colour_retention=50,
        priority=0,
        distribution=(False, 0),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=_STILL,
        brightness_algorithm=0,
    )
    return sparkles, background


def _twinkle(palette: tuple[Rgb, ...], width: int) -> LayeredLayerSpec:
    return preset_layer(
        palette=palette,
        selection=RandomSelection(width, width),
        brightness_blocks=brightness_block(50, 250, 50, 2, 152, 0),
        colour_speed=255,
        colour_retention=2,
        priority=0,
        distribution=(False, 2),
        area=(0, 0),
        brightness_gradient=False,
        selected_movement=_STILL,
        overall_movement=LayeredMovementSpec(2, 0, True, False, 250),
        brightness_algorithm=0,
    )


def _sweep(
    palette: tuple[Rgb, ...],
    width: int,
    *,
    area: tuple[int, int],
    direction: int,
    speed: int,
    change_speed: int,
    priority: int,
) -> LayeredLayerSpec:
    return preset_layer(
        palette=palette,
        selection=QuantitySelection(width, continuous=True),
        brightness_blocks=brightness_block(50, change_speed, 50, 0, 152, 0),
        colour_speed=100,
        colour_retention=0,
        priority=priority,
        distribution=(False, 2),
        area=area,
        brightness_gradient=False,
        selected_movement=LayeredMovementSpec(direction, 0, True, True, speed),
        overall_movement=_STILL,
        brightness_algorithm=0,
    )


def _blooms(lights: int, *, sweep: tuple[Rgb, ...]) -> tuple[tuple[LayeredLayerSpec, ...], ...]:
    """A sweep over twinkles, the same sweep reversed, and two sweeps spreading outwards."""
    twinkles = tuple(_twinkle(MUSIC_PALETTE[index::2], width) for index, width in ((0, 4), (1, 3)))
    forward, backward = (
        (
            *twinkles,
            _sweep(sweep, lights, area=(0, 0), direction=direction, speed=253, change_speed=255, priority=1),
            _sweep(((0, 0, 0),), 1, area=(0, 0), direction=direction, speed=254, change_speed=246, priority=0),
        )
        for direction in (0, 2)
    )
    outwards = tuple(
        _sweep(
            sweep[index::2],
            lights // 2,
            area=(index * 5, 5),
            direction=index * 2,
            speed=250,
            change_speed=255,
            priority=1,
        )
        for index in (0, 1)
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


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    meteor, meteor_reverse = _meteors()
    shower, shower_reverse = _showers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = _blooms(lights, sweep=sweep)
    stack, stack_reverse = _stacks(sweep=sweep)
    brilliant, brilliant_sharp = _brilliant(gradual=True), _brilliant(gradual=False)

    background = Colours("Background", "Background color", 1, 1, start=(BLUE,))
    brilliant_settings = (
        Colours("Colours", "Embellishment color", 4, 8, start=MUSIC_PALETTE),
        background,
        Level("Speed", "Speed", 1, 255, start=250),
        Interval("Brightness", "Relative brightness interval", 0, 255, start=(25, 255)),
    )
    sky_settings = (
        Colours("Colours", "Colours", 2, 8, start=MUSIC_PALETTE),
        Interval(
            "Star size", "Star size", 1, max(1, min(25, lights * 4 // 5)), start=(1, max(1, min(25, lights * 2 // 5)))
        ),
        Level("Speed", "Speed", 150, 255, start=200),
        Level("Brightness", "Relative brightness", 50, 255, start=255),
    )
    meteor_speed = Level("Speed", "Speed", 200, 255, start=253)
    meteor_settings = (Colours("Colours", "Colours", 1, 8, start=MUSIC_PALETTE), meteor_speed)
    shower_settings = (Colours("Colours", "Colours", 3, 8, start=MUSIC_PALETTE), meteor_speed)
    sparkle_settings = (
        Colours("Colours", "Embellishment color", 1, 8, start=MUSIC_PALETTE),
        background,
        Level("Speed", "Speed", 200, 245, start=240),
        Interval("Brightness", "Relative brightness interval", 0, 255, start=(0, 255)),
    )
    bloom_settings = (
        Colours("Bloom colours", "Bloom color", 2, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", "Moving color", 2, 8, start=sweep),
        Level("Brightness", "Relative brightness", 50, 255, start=152),
    )
    stack_settings = (
        Colours("Stack colours", "Stack colors", 1, 8, start=MUSIC_PALETTE),
        Colours("Moving colours", "Moving color", 1, 8, start=sweep),
        Level("Brightness", "Relative brightness", 25, 255, start=140),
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
            (22, 502, "Colorful starry sky", TemplateEditor(_starry_sky(), edit_starry_sky, sky_settings)),
            (23, 503, "Colorful meteor1", TemplateEditor(meteor, edit_meteor, meteor_settings)),
            (24, 503, "Colorful meteor2", TemplateEditor(meteor_reverse, edit_meteor, meteor_settings)),
            (25, 504, "Colorful meteor shower1", TemplateEditor(shower, edit_shower, shower_settings)),
            (26, 504, "Colorful meteor shower2", TemplateEditor(shower_reverse, edit_shower, shower_settings)),
            (27, 505, "Sparkle", TemplateEditor(_sparkle(), _EDIT_SPARKLE, sparkle_settings)),
            (28, 506, "Bloom1", TemplateEditor(bloom, edit_bloom, bloom_settings)),
            (29, 506, "Bloom2", TemplateEditor(bloom_reverse, edit_bloom, bloom_settings)),
            (30, 506, "Bloom3", TemplateEditor(bloom_out, edit_bloom, bloom_settings)),
            (31, 507, "Stack1", TemplateEditor(stack, edit_stack, stack_settings)),
            (32, 507, "Stack2", TemplateEditor(stack_reverse, edit_stack, stack_settings)),
        )
    )
