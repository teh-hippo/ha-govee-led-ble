"""Every registered model by SKU, and the SKU an advertised BLE name names."""

import pkgutil
import re
from importlib import import_module

from .vocab import Model


def _models() -> list[Model]:
    """Every MODEL under models/<sku>/."""
    return [
        import_module(f"{__package__}.{info.name}").MODEL
        for info in pkgutil.iter_modules(import_module(__package__).__path__)
        if info.ispkg and not info.name.startswith("_")
    ]


MODELS: dict[str, Model] = {model.sku: model for model in _models()}

_BLE_NAME = re.compile(
    r"(?:(?:ihoment|Govee|Minger|GBK|GVH)_(H[0-9A-Z]{4,6})(?:_|$)|^GVH?([0-9A-Z]{4,6})(?:_[0-9A-Z]+|[0-9A-Z]{4,6}|$)$"
    r"|^(H[0-9A-Z]{4,6})_[0-9A-Z]+$)",
    re.IGNORECASE,
)


def resolve_model(raw: object) -> str | None:
    """A stored or selected model name, normalised to a registered SKU."""
    candidate = raw.strip().upper() if isinstance(raw, str) else None
    return candidate if candidate in MODELS else None


def model_from_ble_name(name: str | None) -> str | None:
    match = _BLE_NAME.search(name or "")
    if match is None:
        return None
    prefixed, bare, suffixed = match.groups()  # the middle form drops the SKU's leading H
    return resolve_model(prefixed or suffixed or f"H{bare}")
