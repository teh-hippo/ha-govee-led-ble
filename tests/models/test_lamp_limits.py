"""A lamp that states a different limit, starting value or menu gets it."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from custom_components.ha_govee_led_ble.models.music import music_for_parts
from custom_components.ha_govee_led_ble.models.music_effects import fountain, separation
from custom_components.ha_govee_led_ble.models.music_replies import BarColours
from custom_components.ha_govee_led_ble.models.product import Operations
from custom_components.ha_govee_led_ble.models.vocab import MusicCode, Span
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import (
    Layer,
    LayerFit,
    Movement,
    QuantitySelection,
    SceneGeometry,
    layered_effect_body,
)
from tests.identified import resolve_for
from tests.lamps import HRGBIC

PALETTE = ((1, 2, 3), (4, 5, 6))


def test_plain_music_sends_the_colour_the_lamp_states() -> None:
    frame = Operations.plain_music(automatic=(1, 2, 3))(1, 49)
    assert frame[5:8] == bytes((1, 2, 3))


def test_an_upload_takes_the_slots_the_lamp_states() -> None:
    assert Operations.upload_then_start(slots=(3, 9)).route.destination_range == (3, 9)
    assert Operations.upload_then_start(fixed=800).route.destination_range is None
    with pytest.raises(ValueError, match="DIY slots"):
        Operations.upload_then_start()


def test_authored_layers_are_fitted_as_the_lamp_states() -> None:
    movement = Movement(0, 30, 0)
    layer = Layer(0, QuantitySelection(20), 0, (), 0, 0, 0, ((1, 2, 3),), (movement, movement), 0, b"")

    def fitted(lights_per_segment: int, spare_lights: int) -> bytes:
        fit = LayerFit(most_random=25, lights_per_segment=lights_per_segment, spare_lights=spare_lights)
        return layered_effect_body([layer], SceneGeometry(20, fit))

    assert fitted(2, 2) != fitted(5, 2) != fitted(5, 7)


def test_a_lamp_states_its_layer_fit() -> None:
    fit = LayerFit(most_random=9, lights_per_segment=3, spare_lights=1)

    def describe(unit, spec, via, read):
        for item in HRGBIC.describe(unit, spec, via, read):
            yield fit if isinstance(item, LayerFit) else item

    assert resolve_for(replace(HRGBIC, describe=describe)).geometry.layer_fit == fit


def test_music_takes_the_palette_and_directions_the_lamp_states() -> None:
    mode = separation(30, point=Span(1, 5, 3), gradient=False, palette=PALETTE, colours=(1, 8))
    assert mode.preset is not None and mode.preset.palette == PALETTE
    flow = fountain(
        30, fewest_pieces=1, direction="clockwise", palette=PALETTE, directions=("clockwise",), colours=(1, 8)
    )
    assert flow.code == MusicCode.fountain
    assert flow.preset is not None and flow.preset.palette == PALETTE
    assert flow.parameters["direction"].options == ("clockwise",)


def test_a_lamp_is_asked_for_a_register_with_its_own_query() -> None:
    def own_query() -> bytes:
        return b""

    def describe(unit, spec, via, read):
        yield from HRGBIC.describe(unit, spec, via, read)
        yield spec.settings(replace(via.gradual(recover=False), query=own_query))

    assert resolve_for(replace(HRGBIC, describe=describe)).status.queries.gradual is own_query


def test_part_music_starts_with_the_palette_the_lamp_states() -> None:
    mode = separation(30, point=Span(1, 5, 3), gradient=False, palette=PALETTE, colours=(1, 8))
    combined = music_for_parts(
        "both",
        MusicCode.separation,
        {"ring": (mode,)},
        label="Both",
        palette=PALETTE,
        colours=(1, 8),
        ring="separation",
    )
    assert combined.preset is not None and combined.preset.palette == PALETTE


def test_a_black_left_bar_keeps_the_colour_the_lamp_states() -> None:
    black, lit = SimpleNamespace(red=0, green=0, blue=0), SimpleNamespace(red=9, green=9, blue=9)
    body = SimpleNamespace(
        raw_sensitivity=1,
        mode_id=MusicCode.separation,
        sensitivity=1,
        has_fixed_colour=1,
        bar_colours=[black, lit],
        uploaded=False,
    )
    reading = BarColours(black_left=(1, 2, 3))(SimpleNamespace(mode_body=body, mode=0))
    assert reading.fields["music_colour_kept"] == (1, 2, 3)
