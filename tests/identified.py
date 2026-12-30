"""Advertisements that make a product choose given rules, for tests that resolve a product directly."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, fields, replace
from functools import partial
from typing import Any

from custom_components.ha_govee_led_ble.models.identity import (
    Advertised,
    NameChosen,
    ProtocolRules,
    as_reported,
    connect_reads,
    listed_rules,
)
from custom_components.ha_govee_led_ble.models.product import Declaration, Identified, Product, Resolved
from custom_components.ha_govee_led_ble.models.status import Connection, ConnectRead
from custom_components.ha_govee_led_ble.models.upload_terms import AfterLastPacket, FromFirstPacket
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.intents import Intent, upload_terms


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
    connection: Connection,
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
        connection=connection,
        identity_reads=reads,
        hardware=as_reported,
    )


@dataclass(frozen=True, kw_only=True)
class ScenedProduct(Product):
    """A made-up lamp has no folder of scenes, so a test names a real one's."""

    scenes_of: str

    @property
    def scene_folder(self) -> str:
        return self.scenes_of


def with_scenes_of(product: Product, folder: str) -> ScenedProduct:
    return ScenedProduct(**{each.name: getattr(product, each.name) for each in fields(product)}, scenes_of=folder)


def protocol_ids(product: Product) -> frozenset[ProtocolId]:
    return frozenset(pair for each in product.protocols if (pair := _pair(each)) is not None)


def before_write_interval(m: Resolved, intent: Intent) -> float | None:
    """The wait the lamp states before each packet of a request; None: it states none."""
    terms = upload_terms(m, intent)
    return terms.before_write_interval if terms is not None else None


def answered_within(product: Product, seconds: float) -> Product:
    """The lamp with a short deadline for an upload's answer, so a test need not wait out its own."""

    def describe(*parts: Any) -> Iterator[Declaration]:
        for item in product.describe(*parts):
            yield replace(item, seconds=seconds) if isinstance(item, AfterLastPacket | FromFirstPacket) else item

    return replace(product, describe=describe)
