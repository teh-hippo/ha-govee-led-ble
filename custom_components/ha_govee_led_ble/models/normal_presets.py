"""Normal strip templates, selected by family code or one shared scene."""

from .layer_patterns import (
    bloom_layers,
    brilliant_layers,
    meteor_layers,
    shower_layers,
    sparkle_layers,
    stack_layers,
    starry_sky_layers,
)
from .layered_presets import LayeredPreset, refit_bloom
from .music import BLUE, GREEN, RED


def normal_layers(lights: int) -> tuple[LayeredPreset, ...]:
    brilliant = brilliant_layers(gradual=False)
    sky = starry_sky_layers(lights)
    shine = sparkle_layers()
    meteor, meteor_reverse = meteor_layers()
    shower, shower_reverse = shower_layers(lights)
    sweep = (RED, GREEN, BLUE)
    bloom, bloom_reverse, bloom_out = bloom_layers(lights, sweep=sweep)
    stack, stack_reverse = stack_layers(sweep=sweep)
    return tuple(
        LayeredPreset(
            identifier,
            name,
            "advanced",
            layers,
            selector,
            editor_scene_code=2002,
            reply="prefix_status",
            refit=refit_bloom if name.startswith("Bloom") else None,
        )
        for identifier, selector, name, layers in (
            (20, 501, "Brilliant / Colorful 1", brilliant_layers(gradual=True)),
            (21, 501, "Brilliant / Colorful 2", brilliant),
            (22, 502, "Colorful Sky", sky),
            (23, 503, "Meteor 1", meteor),
            (24, 503, "Meteor 2", meteor_reverse),
            (25, 504, "Meteor Shower 1", shower),
            (26, 504, "Meteor Shower 2", shower_reverse),
            (27, 505, "Shine", shine),
            (28, 506, "Bloom 1", bloom),
            (29, 506, "Bloom 2", bloom_reverse),
            (30, 506, "Bloom 3", bloom_out),
            (31, 507, "Stack 1", stack),
            (32, 507, "Stack 2", stack_reverse),
        )
    )
