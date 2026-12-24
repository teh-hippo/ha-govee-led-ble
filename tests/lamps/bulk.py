"""A panel and ring reporting part power and power-on behaviour together."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from tests.lamps import parts


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield from parts.describe(unit, spec, via, read)
    yield spec.settings(via.power_return)
    yield spec.reports(read.bulk_parts)


BULK = Product("HBULK", parts.PARTS.identity, describe)
