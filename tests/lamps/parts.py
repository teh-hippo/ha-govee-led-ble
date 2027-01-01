"""Synthetic lamps with a panel and ring or three independently switched heads."""

from collections.abc import Iterator
from dataclasses import replace

from custom_components.ha_govee_led_ble.models.part_status import individual_switches
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.status import OnReading, PartStatus, Read, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import ACK
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.identified import synthetic
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PLAIN
from tests.lamps.settings import GRADUAL

SWITCHES = PartStatus(
    query=None,
    individual=False,
    wakes_alone=False,
    remembers_appearance=False,
    confirm=ACK,
)


def describe(
    unit: Unit,
    spec: Specification,
    via: Operations,
    read: Reports,
    *,
    remap: bool = False,
    renumber: bool = False,
    later: bool = False,
    dim_ring: bool = True,
    panel_name: str = "panel",
    gradual_14: bool = False,
    status: PartStatus = SWITCHES,
    combined_power_is_on: OnReading | None = None,
) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        combined_power_is_on=combined_power_is_on,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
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
    gradual = via.gradual_14 if gradual_14 else via.gradual
    yield spec.settings(
        gradual(
            GRADUAL, is_on=exactly_one, recover=True, required=True, readable=True, trusts_ack=False, ack_each=False
        )
    )
    yield spec.reports(read.mode, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )
    yield status
    if later and not unit.firmware.at_least("1.01.00"):
        return
    panel: tuple[int, ...] = (15,)
    ring = tuple(range(1, 15))
    if remap and unit.firmware.at_least("1.01.00"):
        panel, ring = ring, panel
    reverse = renumber and not unit.firmware.at_least("1.00.00")
    yield spec.part(
        panel_name,
        int(reverse),
        title="main_light",
        sections=panel,
        power=via.part_switch,
        brightness=via.set_section_levels,
        rgb=via.fill_sections,
        white=white,
    )
    yield spec.part(
        "ring",
        int(not reverse),
        title="back_light",
        sections=ring,
        power=via.part_switch,
        brightness=via.set_section_levels if dim_ring else None,
        rgb=via.fill_sections,
        white=white if dim_ring else None,
    )


def _indexed(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        confirm_power=read.power,
        power_is_on=exactly_one,
        confirm_rgb=None,
        confirm_white=None,
    )
    yield spec.sections(
        3,
        confirm=Read.SEGMENTS,
        confirm_brightness=None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        lowest_brightness=None,
        unlit=(0, 0, 0),
        every_section=via.one_by_one,
    )
    for index, name in enumerate(("bottom", "middle", "top")):
        yield spec.part(name, index, title=name, sections=(index + 1,), power=via.indexed_switch)
    yield individual_switches(wakes_alone=True, remembers_appearance=False, confirm=ACK)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.PARTS),
        read.polled(every_poll=(Read.POWER,), state=(), segments=()),
    )


PARTS = synthetic("HPART", describe, PLAIN)
INDEXED_PARTS = synthetic(
    "HINDEXED",
    _indexed,
    replace(PLAIN, optional_reads=(Read.PARTS,)),
    reads=(),
)
