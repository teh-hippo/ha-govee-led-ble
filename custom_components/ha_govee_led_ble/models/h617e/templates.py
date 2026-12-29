"""The strip's layer templates and what their editors change."""

from functools import partial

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
from ..layered_presets import Colours, Interval, LayeredPreset, Level, TemplateEditor
from ..music import BLUE, GREEN, MUSIC_PALETTE, RED

_DIMMEST_BACKGROUND = 20
_EDIT_BRILLIANT = partial(edit_brilliant, dimmest_background=_DIMMEST_BACKGROUND)
_EDIT_SPARKLE = partial(edit_sparkle, dimmest_background=_DIMMEST_BACKGROUND)

STARTED_WHILE_EDITING = 2002


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    meteor, meteor_reverse = meteor_layers()
    shower, shower_reverse = shower_layers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = bloom_layers(lights, sweep=sweep)
    stack, stack_reverse = stack_layers(sweep=sweep)
    brilliant, brilliant_sharp = brilliant_layers(gradual=True), brilliant_layers(gradual=False)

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
        Level("Brightness", 50, 255, start=255),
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
            (27, 505, "Sparkle", TemplateEditor(sparkle_layers(), _EDIT_SPARKLE, sparkle_settings)),
            (28, 506, "Bloom1", TemplateEditor(bloom, edit_bloom, bloom_settings)),
            (29, 506, "Bloom2", TemplateEditor(bloom_reverse, edit_bloom, bloom_settings)),
            (30, 506, "Bloom3", TemplateEditor(bloom_out, edit_bloom, bloom_settings)),
            (31, 507, "Stack1", TemplateEditor(stack, edit_stack, stack_settings)),
            (32, 507, "Stack2", TemplateEditor(stack_reverse, edit_stack, stack_settings)),
        )
    )
