"""Synthetic lamps with a panel and ring or three independently switched heads."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.identity import product_identity
from custom_components.ha_govee_led_ble.models.part_status import INDIVIDUAL_SWITCHES
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import Connection, Read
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
    early: bool = False,
) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=white)
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.set_section_levels)
    yield spec.settings(via.early_gradual if early else via.gradual)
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


PARTS = Product("HPART", product_identity(protocols=()), describe)
INDEXED_PARTS = Product(
    "HINDEXED", product_identity(protocols=(), versions=()), _indexed, Connection(optional_reads=(Read.PARTS,))
)
