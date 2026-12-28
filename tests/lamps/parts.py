"""Synthetic lamps with a panel and ring or three independently switched heads."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.part_status import INDIVIDUAL_SWITCHES
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing, Read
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
) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=white)
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.gradual_14 if gradual_14 else via.gradual)
    yield spec.reports(read.mode, read.sections(3))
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
    yield spec.light(power=via.power)
    yield spec.sections(3)
    for index, name in enumerate(("bottom", "middle", "top")):
        yield spec.part(name, index, sections=(index + 1,), power=via.indexed_switch)
    yield INDIVIDUAL_SWITCHES


PARTS = synthetic("HPART", describe)
INDEXED_PARTS = synthetic(
    "HINDEXED",
    _indexed,
    Connection(
        section_pages_report_static_appearance_in_any_mode=False,
        optional_reads=(Read.PARTS,),
        pacing=Pacing(identity_interval=0.0),
    ),
    reads=(),
)
