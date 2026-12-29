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
from custom_components.ha_govee_led_ble.models.status import PartStatus, Read
from tests.lamps import parts


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    status = PartStatus(
        bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}),
        individual=False,
        remembers_appearance=False,
        lowest_section_level=0,
    )
    yield from parts.describe(unit, spec, via, read, status=status)
    yield spec.settings(via.power_return("previous", "on", "off", readable=True))


BULK = replace(parts.PARTS, sku="HBULK", describe=describe)
