"""Every registered model by SKU, and the SKU an advertised BLE name names."""

import re

from .check import models
from .vocab import Model

MODELS: dict[str, Model] = {model.sku: model for model in models()}

_BLE_NAME = re.compile(
    r"(?:(?:ihoment|Govee|Minger|GBK|GVH)_(H[0-9A-Z]{4})(?:_|$)|^GVH?([0-9A-Z]{4})(?:_[0-9A-Z]+|[0-9A-Z]{4}|$)$"
    r"|^(H[0-9A-Z]{4})_[0-9A-Z]+$)",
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
    raw = next(group for group in match.groups() if group is not None)
    return resolve_model(raw if len(raw) == 5 else f"H{raw}")
