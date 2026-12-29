"""The layer a new layered effect starts with."""

from ...protocol.writers.effect_bodies import QuantitySelection
from ..layered_presets import LayeredMovementSpec, brightness_block, preset_layer
from ..music import BLUE, RED

BLANK_LAYER = preset_layer(
    palette=(RED, BLUE),
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(20, 128, 20, 0, 255, 0),
    colour_speed=128,
    colour_retention=20,
    area=(0, 10),
    distribution=(False, 1),
    selected_movement=LayeredMovementSpec(0, 1, False, False, 128),
    overall_movement=LayeredMovementSpec(0, 1, False, False, 128),
    priority=0,
    brightness_gradient=False,
)
