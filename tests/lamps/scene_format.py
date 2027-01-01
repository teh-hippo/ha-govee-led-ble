"""A strip with three sections per page on both sides of its scene format change."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from custom_components.ha_govee_led_ble.models.layered_presets import LayerCounts
from custom_components.ha_govee_led_ble.models.music import KEPT, NO_EFFECT, CarryOver, Span
from custom_components.ha_govee_led_ble.models.music_replies import described_music
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.scenes import (
    ALL_LAYERED_OPERATIONS,
    ANY_FORMAT,
    FORMAT_ZERO_LAYERED_OPERATIONS,
)
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import RED
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.identified import synthetic, with_scenes_of
from tests.lamps import choices
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PLAIN
from tests.lamps.layered import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE, twinkles
from tests.lamps.music import strip_music
from tests.lamps.settings import GRADUAL
from tests.lamps.speeds import SPEED_NAMES

DIY_SLOTS = (1, 240)


def _scene_folder() -> str:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if (
            len(scenes) == 240
            and any(scene["name"] == "Dracarys" for scene in scenes)
            and "dreamview" not in (path.parent / f"{path.parent.name}.ksy").read_text(encoding="utf-8")
        ):
            return path.parent.name
    raise RuntimeError("Missing scene format test catalogue")


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    versioned = unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.03")
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.layout(lights=30)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.brush(RED)
    yield spec.sections(
        15,
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.gradual(
            GRADUAL,
            is_on=exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=ALL_LAYERED_OPERATIONS if versioned else FORMAT_ZERO_LAYERED_OPERATIONS,
            scene_formats=ANY_FORMAT,
            compose=None,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=read.mode,
        speed_names=SPEED_NAMES,
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        strip_music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
    )
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.paint(30, choices.paint()),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=15,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Forward and Back", "Backward", "Back and Forward"),
        brightness_types=("Unified", "Gradient"),
        distributions=(
            ("Unified", ()),
            ("By IC", ("Forward", "Backward")),
            ("By Segment", ("Forward", "Backward")),
            ("By Segment with Gradient", ("Forward", "Backward")),
        ),
    )
    yield spec.design(
        unit.menu.layers(twinkles),
        via.upload_then_start_as_scene(
            default=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
            authored_before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.reports(read.mode, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


HSCENEFORMAT = with_scenes_of(
    synthetic(
        "HSCENEFORMAT",
        describe,
        replace(PLAIN, section_pages_report_static_appearance_in_any_mode=True),
        protocols=("10/1",),
    ),
    _scene_folder(),
)
