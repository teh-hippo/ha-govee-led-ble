"""Advertisements that make a product choose given rules, for tests that resolve a product directly."""

from collections.abc import Callable, Iterable
from functools import partial
from typing import Any

from custom_components.ha_govee_led_ble.models.identity import (
    Advertised,
    NameChosen,
    ProtocolRules,
    connect_reads,
    listed_rules,
)
from custom_components.ha_govee_led_ble.models.product import Declaration, Identified, Product, Resolved
from custom_components.ha_govee_led_ble.models.status import Connection, ConnectRead, Pacing
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId


def names(sku: str) -> tuple[str, ...]:
    return f"ihoment_{sku}_EEFF", f"GBK_{sku}_EEFF", f"GVH{sku[1:]}_EEFF", f"GV{sku[1:]}EEFF", f"Govee_{sku}_EEFF"


def _pair(protocol: str | ProtocolId | None) -> ProtocolId | None:
    if protocol is None or isinstance(protocol, ProtocolId):
        return protocol
    kind, code = protocol.split("/")
    return ProtocolId(int(kind), int(code))


FIRST_LISTED = "first listed"


def identified(
    product: Product, protocol: str | ProtocolId | None = FIRST_LISTED, *, name: str | None = None
) -> Identified:
    """The first advertisement that selects `protocol`'s rules, or the name-chosen controller when it is None.

    Left out, `protocol` is the product's first listed ID, or none for a product with a name-chosen route. When no
    advertisement selects rules, the first refused decision is returned, so resolving it raises."""
    if protocol == FIRST_LISTED:
        protocol = None if product.name_chosen else product.protocols[0]
    pair = _pair(protocol)
    candidates = [
        product.identified(Advertised(each, pair, settled=True)) for each in ((name,) if name else names(product.sku))
    ]
    for wanted in (
        lambda d: isinstance(d, ProtocolRules) and d.rules == str(pair),
        lambda d: isinstance(d, ProtocolRules) and d.reported == pair,
        lambda d: isinstance(d, NameChosen),
    ):
        if found := next((each for each in candidates if wanted(each.decision)), None):
            return found
    return candidates[0]


def resolve_for(
    product: Product, protocol: str | ProtocolId | None = FIRST_LISTED, *, name: str | None = None, **facts: Any
) -> Resolved:
    return product.resolve(identified(product, protocol, name=name), **facts)


def synthetic(
    sku: str,
    describe: Callable[..., Iterable[Declaration]],
    connection: Connection | None = None,
    *,
    protocols: tuple[str, ...] = ("1/1",),
    reads: tuple[ConnectRead, ...] = connect_reads(versions=("firmware", "hardware")),
) -> Product:
    """A made-up lamp whose listed `protocols` select their rules."""
    return Product(
        sku,
        protocols=protocols,
        name_chosen=False,
        identify=partial(listed_rules, protocols=protocols),
        describe=describe,
        connection=connection
        or Connection(
            section_pages_report_static_appearance_in_any_mode=False,
            pacing=Pacing(identity_interval=0.0),
            bulk_partial=False,
        ),
        identity_reads=reads,
    )


def protocol_ids(product: Product) -> frozenset[ProtocolId]:
    return frozenset(pair for each in product.protocols if (pair := _pair(each)) is not None)
