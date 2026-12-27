"""Look up registered models by SKU or Bluetooth name."""

import pkgutil
import re
from importlib import import_module

from .identity import discovery_sku
from .product import Product, reported_hardware
from .status import VERSION_READS, Connection


def _models() -> dict[str, Product]:
    products = {}
    for info in pkgutil.iter_modules(import_module(__package__).__path__):
        if info.ispkg and not info.name.startswith("_"):
            package = import_module(f"{__package__}.{info.name}")
            sku = info.name.upper()
            products[sku] = Product(
                sku,
                protocols=package.protocols,
                name_chosen=package.name_chosen,
                identify=package.identify,
                describe=package.describe,
                connection=getattr(package, "connection", Connection()),
                layer_templates=getattr(package, "layer_templates", None),
                identity_reads=getattr(package, "identity_reads", VERSION_READS),
                name_chosen_reads=getattr(package, "name_chosen_reads", None),
                hardware=getattr(package, "hardware", reported_hardware),
            )
    return products


MODELS = _models()

_BLE_NAME = re.compile(
    r"""
    (?:ihoment|Govee|Minger|GBK|GVH)_(H[0-9A-Z]{4,6})(?:_|$)
    | ^GVH?([0-9A-Z]{4,6})(?:_[0-9A-Z]+|[0-9A-Z]{4,6}|$)$
    | ^(H[0-9A-Z]{4,6})_[0-9A-Z]+$
    """,
    re.IGNORECASE | re.VERBOSE,
)


def resolve_model(raw: object) -> str | None:
    """A stored or selected model name, normalised to a registered SKU."""
    candidate = raw.strip().upper() if isinstance(raw, str) else None
    return candidate if candidate in MODELS else None


def model_from_ble_name(name: str | None) -> str | None:
    """Identify the SKU for a mismatch check, including legacy names not eligible for discovery."""
    if name and (sku := discovery_model_from_ble_name(name)):
        return sku
    match = _BLE_NAME.search(name or "")
    if match is None:
        return None
    branded_sku, gv_suffix, unbranded_sku = match.groups()
    return resolve_model(branded_sku or unbranded_sku or f"H{gv_suffix}")


def discovery_model_from_ble_name(name: str) -> str | None:
    """Identify a candidate for automatic setup from its advertised name."""
    return resolve_model(discovery_sku(name)) if name else None
