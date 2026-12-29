"""A strip whose identity selects the segment page size."""

import json
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models.music import Span
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing, Read
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.identified import synthetic
from tests.lamps import choices
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import BLANK_LAYER, twinkles
from tests.lamps.music import strip_music

DIY_SLOTS = (1, 240)


def _scene_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 12747 for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing segment test catalogue")


_SCENES = _scene_menu()


def describe(
    unit: Unit,
    spec: Specification,
    via: Operations,
    read: Reports,
    *,
    scaled: bool = False,
    confirm_white: bool = False,
) -> Iterator[Declaration]:
    four = unit.protocol == "3/1" and unit.hardware.at_least("3.00.00")
    versioned = unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.02")
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(6, 254, confirm=read.brightness) if scaled else via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_white=Read.SEGMENTS if confirm_white else None,
        confirm_rgb=read.ack,
    )
    yield spec.sections(
        15,
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.scenes(
        _SCENES,
        via.layered_scenes(any_scene_format=versioned),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        strip_music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(unit.menu.paint(15, choices.paint()), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode)
    yield spec.layer_limits(
        layers=5,
        colours=6,
        fewest_colours=1,
        brightness_patterns=3,
        blank=BLANK_LAYER,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Backward", "Forward and Back", "Back and Forward"),
    )
    yield spec.layer_fit(most_random=25, lights_per_segment=2, spare_lights=2)
    yield spec.design(unit.menu.layers(twinkles), via.upload_then_start_as_scene(default=402), confirm=read.mode)
    yield spec.reports(read.mode, read.sections(4 if four else 3, colour_only=False, combined=False, colour=None))


HPAGES = synthetic(
    "HPAGES",
    describe,
    Connection(
        section_pages_report_static_appearance_in_any_mode=True,
        pacing=Pacing(identity_interval=0.0),
        bulk_partial=False,
    ),
    protocols=("2/1", "3/1"),
)
