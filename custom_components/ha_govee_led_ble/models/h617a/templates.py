"""The strip's layer templates."""

from ..layer_patterns import (
    bloom_layers,
    brilliant_layers,
    meteor_layers,
    shower_layers,
    sparkle_layers,
    stack_layers,
    starry_sky_layers,
)
from ..layered_presets import LayeredPreset, refit_bloom
from ..music import BLUE, GREEN, RED

STARTED_WHILE_EDITING = 2002


def templates(lights: int) -> tuple[LayeredPreset, ...]:
    meteor, meteor_reverse = meteor_layers()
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
            (20, 501, "Brilliant 1", brilliant_layers(gradual=True), None),
            (21, 501, "Brilliant 2", brilliant_layers(gradual=False), None),
            (22, 502, "Colorful starry sky", starry_sky_layers(lights), None),
            (23, 503, "Colorful meteor 1", meteor, None),
            (24, 503, "Colorful meteor 2", meteor_reverse, None),
            (25, 504, "Colorful meteor shower 1", shower, None),
            (26, 504, "Colorful meteor shower 2", shower_reverse, None),
            (27, 505, "Sparkle", sparkle_layers(), None),
            (28, 506, "Bloom 1", bloom, refit_bloom),
            (29, 506, "Bloom 2", bloom_reverse, refit_bloom),
            (30, 506, "Bloom 3", bloom_out, refit_bloom),
            (31, 507, "Stack 1", stack, None),
            (32, 507, "Stack 2", stack_reverse, None),
        )
    )
