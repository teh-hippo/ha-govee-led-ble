"""The layer a new layered effect starts with, and the fill patterns a layer offers."""

from ...protocol.writers.effect_bodies import QuantitySelection
from ..layered_presets import (
    FillParameter,
    FillPattern,
    LayeredMovementSpec,
    brightness_block,
    preset_layer,
)
from ..music import BLUE, RED

BLANK_LAYER = preset_layer(
    palette=(RED, BLUE),
    # its pattern only: a new layer takes the counts that pattern starts with
    selection=QuantitySelection(0, continuous=True),
    brightness_blocks=brightness_block(20, 128, 20, 0, 255, 0),
    colour_speed=128,
    colour_retention=20,
    area=(0, 10),
    distribution=(False, 1),
    selected_movement=LayeredMovementSpec(0, 0, False, False, 128),
    overall_movement=LayeredMovementSpec(0, 0, False, False, 128),
    priority=0,
    brightness_gradient=False,
    brightness_algorithm=0,
)

MOVE_DISTANCE = FillParameter("distance", "Moving Interval", minimum=0, share=1, less=2, at_most=255, start=0)

FILL_PATTERNS = (
    FillPattern(
        1,
        "Select IC Continuously",
        (
            FillParameter(
                "quantity",
                "Number of IC",
                minimum=1,
                share=1,
                less=0,
                at_most=65535,
                start=None,
            ),
        ),
    ),
    FillPattern(
        2,
        "Select IC Randomly",
        (
            FillParameter(
                "param_2",
                "IC Minimum",
                minimum=1,
                share=1,
                less=0,
                at_most=25,
                start=1,
                not_above="param_1",
            ),
            FillParameter(
                "param_1",
                "IC Maximum",
                minimum=1,
                share=1,
                less=0,
                at_most=25,
                start=None,
                not_below="param_2",
            ),
        ),
    ),
    FillPattern(
        0,
        "Subsection",
        (
            FillParameter(
                "quantity",
                "Number of Segment",
                minimum=1,
                share=2,
                less=0,
                at_most=65535,
                start=None,
            ),
        ),
    ),
    FillPattern(
        3,
        "Customize Segment",
        (
            FillParameter(
                "param_1",
                "Number of IC in Each Segment",
                minimum=1,
                share=1,
                less=0,
                at_most=255,
                start=1,
            ),
            FillParameter(
                "param_2",
                "Number of IC in Each Interval",
                minimum=0,
                share=1,
                less=2,
                at_most=255,
                start=0,
            ),
        ),
    ),
)
