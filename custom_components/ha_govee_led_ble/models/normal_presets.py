"""Normal strip templates, selected by family code or one shared scene."""

from dataclasses import replace

from ..protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .layer_patterns import bloom_layers, meteor_layers, shower_layers, stack_layers
from .layered_presets import LayeredMovementSpec, LayeredPreset, refit_bloom
from .layered_presets import _brightness as brightness_block
from .layered_presets import _layer as preset_layer
from .music import BLUE, GREEN, MUSIC_PALETTE, RED


def normal_layers(lights: int) -> tuple[LayeredPreset, ...]:
    brilliant = (
        preset_layer(
            palette=(BLUE,),
            selection=QuantitySelection(1),
            brightness_blocks=brightness_block(0, 0, 0, 1, 25, 25),
            colour_speed=250,
            colour_retention=0,
            distribution=(False, 2),
        ),
        preset_layer(
            palette=MUSIC_PALETTE[::2],
            selection=RandomSelection(10, 5),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 2),
            priority=1,
        ),
        preset_layer(
            palette=MUSIC_PALETTE[1::2],
            selection=RandomSelection(30, 10),
            brightness_blocks=brightness_block(0, 200, 0, 1, 255, 25),
            colour_speed=250,
            colour_retention=10,
            distribution=(False, 1),
            priority=2,
        ),
    )
    star_max = max(1, min(25, lights * 2 // 5))
    sky = tuple(
        preset_layer(
            palette=palette,
            selection=RandomSelection(star_max, 1),
            brightness_blocks=brightness_block(retention, 200, retention, 1, 255, low),
            colour_speed=200,
            colour_retention=50,
            distribution=(False, 2),
            selected_movement=LayeredMovementSpec(0, 0, False, False, 0),
            priority=priority,
        )
        for palette, retention, low, priority in ((MUSIC_PALETTE[::2], 50, 0, 1), (MUSIC_PALETTE[1::2], 20, 50, 0))
    )
    shine = (
        preset_layer(
            palette=MUSIC_PALETTE,
            selection=RandomSelection(20, 10),
            brightness_blocks=brightness_block(0, 240, 0, 0, 255, 0),
            colour_speed=240,
            colour_retention=0,
            distribution=(False, 1),
            brightness_gradient=True,
            selected_movement=LayeredMovementSpec(0, 0, False, False, 240),
            overall_movement=LayeredMovementSpec(0, 1, True, False, 240),
            priority=1,
        ),
        preset_layer(
            palette=(BLUE,),
            selection=QuantitySelection(0, continuous=True),
            brightness_blocks=brightness_block(0, 0, 0, 0, 20, 20),
            colour_speed=0,
            colour_retention=50,
        ),
    )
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
            (20, 501, "Brilliant / Colorful 1", tuple(replace(layer, colour_retention=50) for layer in brilliant)),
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
