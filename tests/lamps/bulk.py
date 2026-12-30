"""A panel and ring reporting part power and power-on behaviour together."""

from collections.abc import Iterator
from dataclasses import replace

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import READ_BY_NAME, PartStatus, Read, not_zero
from tests.lamps import parts
from tests.lamps.settings import POWER_ON


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    status = PartStatus(
        query=READ_BY_NAME,
        individual=False,
        remembers_appearance=False,
        lowest_section_level=0,
        confirm=Read.PARTS,
        restore_order="as listed",
    )
    yield from parts.describe(unit, spec, via, read, status=status, combined_power_is_on=not_zero)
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
    yield spec.reports(read.bulk(Read.POWER_ON_BEHAVIOUR, Read.PARTS, partial=False))


BULK = replace(parts.PARTS, sku="HBULK", describe=describe)
