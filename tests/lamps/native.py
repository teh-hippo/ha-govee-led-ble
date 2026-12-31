"""Native ceiling and accumulation upload products."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.scenes import EVERY_SCENE_OPERATION
from custom_components.ha_govee_led_ble.models.status import READ_BY_NAME, PartStatus, Read, exactly_one, not_zero
from custom_components.ha_govee_led_ble.models.vocab import RED
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import composed_scene
from tests.identified import synthetic, with_scenes_of
from tests.lamps import choices
from tests.lamps.colour import SECTIONED, WHOLE
from tests.lamps.connection import PLAIN
from tests.lamps.settings import POWER_ON
from tests.lamps.speeds import SPEED_NAMES


def _scene_folder() -> str:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_type") == 5 and "layer_speeds" in scene.get("speed", {}) for scene in scenes):
            return path.parent.name
    raise RuntimeError("Missing native scene test catalogue")


_NATIVE = choices.editor("native_diy")
_PART_STATUS = PartStatus(
    query=READ_BY_NAME,
    individual=False,
    wakes_alone=False,
    remembers_appearance=False,
    confirm=Read.PARTS,
)
_ACCUMULATION = choices.editor("accumulation")


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    levels = unit.protocol in ("1/2", "1/3")
    split = levels or unit.protocol == "1/0"
    whole = unit.protocol == "1/1"
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    part_white = white if split and unit.protocol != "1/2" else None
    part_rgb = via.fill_sections if split else None
    yield spec.layout(lights=133)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        combined_power_is_on=not_zero,
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=WHOLE if whole else SECTIONED if split else None,
        white=white if whole or split else None,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    if not whole:
        yield spec.sections(
            13,
            rgb=SECTIONED if split else None,
            white=part_white,
            brightness=via.set_section_levels if levels else None,
            lowest_brightness=1 if levels else None,
            unlit=(0, 0, 0),
            confirm=Read.SEGMENTS,
            confirm_brightness=Read.SEGMENTS if levels else None,
            white_reach=as_picked,
            brightness_reach=as_picked,
            every_section=via.one_by_one,
        )
    yield spec.part(
        "panel",
        0,
        title="main_light",
        sections=(13,) if split else (),
        power=via.part_switch,
        brightness=via.set_section_levels if levels else None,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.part(
        "ring",
        1,
        title="back_light",
        sections=tuple(range(1, 13)) if split else (),
        power=via.part_switch,
        brightness=via.set_section_levels if levels else None,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.settings(
        via.power_return(
            POWER_ON,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            compose=composed_scene,
            palette_colours=None,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=read.mode,
        speed_names=SPEED_NAMES,
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.design(
        unit.menu.native_diy(_NATIVE),
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.native_paint,
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    yield _PART_STATUS
    yield spec.reports(read.mode)
    if split:
        yield spec.reports(read.sections(4, colour_only=False, colour=None))
    pages = (Read.SEGMENTS,) if levels else ()
    connect = (Read.SEGMENTS,) if split and not levels else ()
    yield spec.reports(
        read.bulk(Read.POWER_ON_BEHAVIOUR, Read.PARTS, *pages, partial=False),
        read.on_connect(Read.POWER, Read.COLOUR_MODE, *connect),
        read.polled(every_poll=(Read.POWER,), state=(Read.COLOUR_MODE,), segments=connect),
    )


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.layout(lights=133)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        confirm_power=read.power,
        power_is_on=exactly_one,
        combined_power_is_on=not_zero,
        brightness=via.percent(confirm=read.ack),
        confirm_rgb=None,
        confirm_white=None,
    )
    yield spec.sections(
        13,
        confirm=Read.SEGMENTS,
        confirm_brightness=None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        lowest_brightness=None,
        unlit=(0, 0, 0),
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.power_return(
            POWER_ON,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            compose=composed_scene,
            palette_colours=None,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=read.mode,
        speed_names=SPEED_NAMES,
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.design(
        unit.menu.accumulation(_ACCUMULATION),
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.reports(
        read.mode,
        read.bulk(Read.POWER_ON_BEHAVIOUR, partial=False),
        read.on_connect(Read.POWER, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.COLOUR_MODE,), segments=()),
    )


NATIVE = with_scenes_of(synthetic("HNATIVE", describe, PLAIN, protocols=("1/1", "1/2", "1/3", "1/0")), _scene_folder())
ACCUMULATION = replace(NATIVE, sku="HACCUMULATION", describe=_accumulation)
