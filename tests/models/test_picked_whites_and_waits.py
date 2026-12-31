"""Bytes and waits from the reference for choices several lamps make for themselves."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Capability
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    LayeredEffect,
    PaintDiy,
    Scene,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from tests.identified import before_write_interval, resolve_for

TV_BACKLIGHTS = ("H6097", "H6099", "H605C", "H66A0", "H8604")
SWATCH = (255, 185, 105)  # 3000 K on the white table
PAINT = PaintDiy(0, 50, 100, (0, 0, 0), None, (((255, 0, 0), (0,)),), 1)
LAYERED = LayeredEffect((), 1, reply="status")


@pytest.mark.parametrize("sku", [*TV_BACKLIGHTS, "H6199"])
def test_a_picked_white_is_sent_as_that_white(sku: str) -> None:
    protocol = "2/1" if sku == "H6199" else "1/1"
    sent = frames(resolve_for(MODELS[sku], protocol=protocol), Colour(SWATCH))[-1]
    assert sent[:12] == bytes.fromhex("33051501ffffff0bb8ffb969")


@pytest.mark.parametrize(
    ("colour", "sent"), [((255, 0, 0), "33050bff000007d0"), (SWATCH, "33050bffb9690bb8")], ids=["red", "white"]
)
def test_h6199_1_1_sends_a_temperature_with_every_picked_colour(colour: tuple[int, int, int], sent: str) -> None:
    packet = frames(resolve_for(MODELS["H6199"], protocol="1/1"), Colour(colour))[-1]
    assert packet[:8] == bytes.fromhex(sent)


@pytest.mark.parametrize("sku", TV_BACKLIGHTS)
@pytest.mark.parametrize(
    ("hardware", "scene", "drawn"),
    [("1.00.01", 0.12, 0.12), ("2.01.00", 0.12, 0.0), ("2.02.00", 0.0, 0.0), ("3.02.01", 0.0, 0.0)],
)
def test_tv_backlight_upload_waits(sku: str, hardware: str, scene: float, drawn: float) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1", hardware=hardware)
    assert model.scenes is not None
    assert before_write_interval(model, Scene(next(iter(model.scenes.by_name)))) == scene
    assert (before_write_interval(model, LAYERED) or 0.0) == drawn
    assert (before_write_interval(model, PAINT) or 0.0) == (0.0 if sku == "H8604" else drawn)


def test_h605c_offers_no_camera_position() -> None:
    model = resolve_for(MODELS["H605C"])
    assert "camera_position" not in {getattr(each, "name", None) for each in model.settings}


SCENE_UPLOAD_WAITS = (
    "H607C H6042 H6046 H6072 H6076 H60A1 H60A4 H60B0 H60B2 H1771 H7020 H7025 H7029 H7046 H705A H705F H70C2"
).split()


@pytest.mark.parametrize("sku", SCENE_UPLOAD_WAITS)
@pytest.mark.parametrize(
    ("hardware", "wait"), [("1.00.01", 0.12), ("2.01.00", 0.12), ("2.02.00", 0.0), ("3.02.01", 0.0)]
)
def test_catalogue_scene_uploads_wait_on_the_oldest_hardware(sku: str, hardware: str, wait: float) -> None:
    model = resolve_for(MODELS[sku], hardware=hardware)
    assert model.scenes is not None
    assert model.scenes.before_write_interval == wait


@pytest.mark.parametrize("sku", ["H705A", "H705F", "H70C2"])
def test_layered_uploads_wait_on_hardware_1(sku: str) -> None:
    for hardware, wait in (("1.00.01", 0.12), ("2.01.00", 0.0)):
        assert before_write_interval(resolve_for(MODELS[sku], hardware=hardware), LAYERED) == wait


@pytest.mark.parametrize("sku", ["H7020", "H7029"])
def test_only_template_layers_wait_on_hardware_1(sku: str) -> None:
    model = resolve_for(MODELS[sku], hardware="1.00.01")
    assert before_write_interval(model, LAYERED) == 0.0
    assert before_write_interval(model, LayeredEffect((), 508, scene=True, reply="status")) == 0.12


@pytest.mark.parametrize(("sku", "on_2_01"), [("H6076", 0.0), ("H607C", 0.12), ("H705A", 0.12), ("H705F", 0.12)])
def test_paint_waits_on_the_oldest_hardware(sku: str, on_2_01: float) -> None:
    for hardware, wait in (("1.00.01", 0.12), ("2.01.00", on_2_01), ("2.02.00", 0.0), ("3.02.01", 0.0)):
        assert before_write_interval(resolve_for(MODELS[sku], hardware=hardware), PAINT) == wait


@pytest.mark.parametrize(("sku", "families"), [("H7046", (891, 894, 895)), ("H1771", (957,))])
def test_scenes_sent_as_a_diy_effect_do_not_wait(sku: str, families: tuple[int, ...]) -> None:
    model = resolve_for(MODELS[sku], hardware="1.00.01")
    assert {model.native_families[family].before_write_interval for family in families} == {0.0}


@pytest.mark.parametrize(
    ("sku", "sent"),
    [
        *(
            (sku, "33051501ffffff0bb8ffb969")
            for sku in (
                "H1771 H6042 H6046 H6076 H607C H60A1 H60A4 H60B2 H7020 H7025 H7029 H7046 H705A H705F H70C2"
            ).split()
        ),
        ("H6072", "330514ffffff0bb8ffb969"),
        ("H60B0", "33050dffffff0bb8ffb969"),
        ("H70B1", "33050dffb9690bb8ffb969"),
    ],
)
def test_a_picked_white_takes_the_temperature_form_of_the_lamp(sku: str, sent: str) -> None:
    packet = frames(resolve_for(MODELS[sku]), Colour(SWATCH))[-1]
    assert packet.startswith(bytes.fromhex(sent))


@pytest.mark.parametrize("sku", ["H6042", "H6046", "H6072", "H6076", "H607C"])
def test_floor_lamp_layered_uploads_wait_on_the_oldest_hardware(sku: str) -> None:
    for hardware, wait in (("1.00.01", 0.12), ("2.01.00", 0.12), ("2.02.00", 0.0)):
        model = resolve_for(MODELS[sku], protocol="2/1", firmware="9.99.99", hardware=hardware)
        assert (before_write_interval(model, LAYERED) or 0.0) == wait


@pytest.mark.parametrize(
    ("protocol", "sent"),
    [("1/1", "33050dffb9690bb8ffb969"), *((pair, "33051501ffffff0bb8ffb969ff1f") for pair in ("1/2", "1/3", "1/4"))],
)
def test_h60a6_sends_a_picked_white_as_that_white(protocol: str, sent: str) -> None:
    packet = frames(resolve_for(MODELS["H60A6"], protocol=protocol), Colour(SWATCH))[-1]
    assert packet.startswith(bytes.fromhex(sent))


@pytest.mark.parametrize(
    ("protocol", "sent"),
    [("1/1", "33050dffffff0bb8ffb969"), *((pair, "33051501ffffff0bb8ffb969ff1f") for pair in ("1/2", "1/3", "1/4"))],
)
def test_h60a6_sends_a_temperature_to_the_whole_lamp(protocol: str, sent: str) -> None:
    packet = frames(resolve_for(MODELS["H60A6"], protocol=protocol), ColourTemp(3000))[-1]
    assert packet.startswith(bytes.fromhex(sent))


@pytest.mark.parametrize(("protocol", "offered"), [("1/1", False), ("1/2", False), ("1/3", True), ("1/4", True)])
def test_h60a6_parts_and_sections_offer_white_from_1_3(protocol: str, offered: bool) -> None:
    model = resolve_for(MODELS["H60A6"], protocol=protocol)
    assert (Capability.SEGMENT_COLOUR_TEMP in model.capabilities) is offered
    assert model.parts
    for part in model.parts:
        assert (Capability.COLOUR_TEMP in part.capabilities) is offered


def test_h60a6_shows_a_picked_white_as_a_colour_where_sections_offer_no_temperature() -> None:
    for protocol, shown in (("1/2", SWATCH), ("1/3", 3000)):
        fields = requested_fields(resolve_for(MODELS["H60A6"], protocol=protocol), Colour(SWATCH))
        assert {fields["colour", section] for section in range(1, 14)} == {shown}


@pytest.mark.parametrize(("hardware", "minimum"), [("1.04.02", 2200), ("1.04.03", 2700)])
def test_h60a1_whites_start_warmer_on_older_hardware(hardware: str, minimum: int) -> None:
    whites = resolve_for(MODELS["H60A1"], hardware=hardware).commands.whites
    assert whites is not None and whites.display_bounds == (minimum, 6500)


@pytest.mark.parametrize(("hardware", "wait"), [("1.00.00", 0.12), ("2.01.00", 0.12), ("3.00.00", 0.0)])
def test_scene_waits_follow_the_hardware_and_the_scene_kind(hardware: str, wait: float) -> None:
    ring, projector = (resolve_for(MODELS[sku], hardware=hardware) for sku in ("H60A6", "H6093"))
    assert ring.scenes is not None and projector.scenes is not None
    assert {before_write_interval(projector, Scene(key)) for key in projector.scenes.by_name} == {wait}
    waits = {scene.native_family: before_write_interval(ring, Scene(key)) for key, scene in ring.scenes.by_name.items()}
    assert waits == {None: wait, 797: 0.0, 798: 0.015}
