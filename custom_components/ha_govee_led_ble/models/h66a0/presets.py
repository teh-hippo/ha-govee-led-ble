"""The strip's layer templates and what their editors change."""

from ..layer_patterns import (
    bloom_layers,
    edit_bloom,
    edit_meteor,
    edit_shower,
    edit_stack,
    meteor_layers,
    shower_layers,
    stack_layers,
)
from ..layered_presets import Colours, LayeredPreset, Level, TemplateEditor
from ..music import BLUE, GREEN, MUSIC_PALETTE, RED

STARTED_WHILE_EDITING = 2002
_MAX_SELECTION_WIDTH = 0xFFFF


def layers(lights: int) -> tuple[LayeredPreset, ...]:
    if type(lights) is not int or not 1 <= lights <= _MAX_SELECTION_WIDTH:
        raise ValueError("template geometry needs a positive two-byte IC count")
    meteor, meteor_reverse = meteor_layers()
    shower, shower_reverse = shower_layers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = bloom_layers(lights, sweep=sweep)
    stack, stack_reverse = stack_layers(sweep=sweep)

    meteor_speed = Level("Speed", 200, 255, start=253)
    meteor_settings = (Colours("Colours", 1, 8, start=MUSIC_PALETTE), meteor_speed)
    shower_settings = (Colours("Colours", 3, 8, start=MUSIC_PALETTE), meteor_speed)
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
