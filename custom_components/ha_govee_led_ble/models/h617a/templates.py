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
            refit=refit_bloom if name.startswith("Bloom") else None,
        )
        for identifier, scene, name, layers in (
            (20, 501, "Brilliant 1", brilliant_layers(gradual=True)),
            (21, 501, "Brilliant 2", brilliant_layers(gradual=False)),
            (22, 502, "Colorful starry sky", starry_sky_layers(lights)),
            (23, 503, "Colorful meteor 1", meteor),
            (24, 503, "Colorful meteor 2", meteor_reverse),
            (25, 504, "Colorful meteor shower 1", shower),
            (26, 504, "Colorful meteor shower 2", shower_reverse),
            (27, 505, "Sparkle", sparkle_layers()),
            (28, 506, "Bloom 1", bloom),
            (29, 506, "Bloom 2", bloom_reverse),
            (30, 506, "Bloom 3", bloom_out),
            (31, 507, "Stack 1", stack),
            (32, 507, "Stack 2", stack_reverse),
        )
    )
