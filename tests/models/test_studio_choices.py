"""What a lamp states for Studio is what Studio offers and the compiler takes."""

import pytest

from custom_components.ha_govee_led_ble.models.authoring import PaletteFamily
from custom_components.ha_govee_led_ble.models.drawing import Canvas, Drawing, Slider
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype


def test_every_offered_drawing_action_needs_a_name() -> None:
    off = Slider(0, 1, 0)
    with pytest.raises(ValueError, match="have no name"):
        Drawing(
            Canvas(1, 1, 1, speed_min=0),
            lambda *_: b"",
            duration=off,
            actions={"all": (0,)},
            action_names={},
            speed=0,
            slowest=0,
            modes=(),
            colour=(0, 0, 0),
            background=(0, 0, 0),
            brightness=off,
            moving_speed=None,
            subtype=Subtype.native_layers,
            pictures=False,
        )


def test_a_single_secondary_colour_states_where_it_starts() -> None:
    with pytest.raises(ValueError, match="where that starts"):
        PaletteFamily(
            1,
            "one",
            "One",
            palette_max=8,
            palette_min=1,
            supports_multi=False,
            secondary_bounds=(1, 1),
            speed_default=50,
            rate="speed",
        )
