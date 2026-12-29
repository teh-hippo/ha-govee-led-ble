"""Synthetic lamps with a panel and ring or three independently switched heads."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.part_status import individual_switches
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import NO_PART_STATUS, Connection, Pacing, PartStatus, Read
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.identified import synthetic
from tests.lamps.colour import SECTIONED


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
    status: PartStatus = NO_PART_STATUS,
) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.light(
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
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.settings(via.gradual_14(recover=True) if gradual_14 else via.gradual(recover=True))
    yield spec.reports(read.mode, read.sections(3, colour_only=False, combined=False, colour=None))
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
        sections=panel,
        power=via.part_switch,
        brightness=via.part_level,
        rgb=via.fill_sections,
        white=white,
    )
    yield spec.part(
        "ring",
        int(not reverse),
        sections=ring,
        power=via.part_switch,
        brightness=via.set_section_levels if dim_ring else None,
        rgb=via.fill_sections,
        white=white if dim_ring else None,
    )


def _indexed(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, confirm_rgb=None, confirm_white=None)
    yield spec.sections(3, confirm=Read.SEGMENTS, confirm_brightness=None)
    for index, name in enumerate(("bottom", "middle", "top")):
        yield spec.part(name, index, sections=(index + 1,), power=via.indexed_switch)
    yield individual_switches(remembers_appearance=False, lowest_section_level=0)


PARTS = synthetic("HPART", describe)
INDEXED_PARTS = synthetic(
    "HINDEXED",
    _indexed,
    Connection(
        section_pages_report_static_appearance_in_any_mode=False,
        optional_reads=(Read.PARTS,),
        pacing=Pacing(identity_interval=0.0),
        bulk_partial=False,
    ),
    reads=(),
)
