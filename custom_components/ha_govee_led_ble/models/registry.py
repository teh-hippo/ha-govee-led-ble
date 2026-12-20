"""Look up registered models by SKU or Bluetooth name."""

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
    r"""
    (?:ihoment|Govee|Minger|GBK|GVH)_(H[0-9A-Z]{4,6})(?:_|$)
    | ^GVH?([0-9A-Z]{4,6})(?:_[0-9A-Z]+|[0-9A-Z]{4,6}|$)$
    | ^(H[0-9A-Z]{4,6})_[0-9A-Z]+$
    """,
    re.IGNORECASE | re.VERBOSE,
)
_BRANDED_NAME = re.compile(r"(?:ihoment|Govee|Minger|GBK)_(H[0-9A-Z]+)_[^_]+")
_GVH_SUFFIX = re.compile(r"[0-9A-Z]+", re.IGNORECASE | re.ASCII)
_COMPACT_GV_MIN_LENGTH = 10
_COMPACT_GVH_MIN_LENGTH = 11


def resolve_model(raw: object) -> str | None:
    """A stored or selected model name, normalised to a registered SKU."""
    candidate = raw.strip().upper() if isinstance(raw, str) else None
    return candidate if candidate in MODELS else None


def model_from_ble_name(name: str | None) -> str | None:
    """Identify the SKU for a mismatch check, including legacy names not eligible for discovery."""
    match = _BLE_NAME.search(name or "")
    if match is None:
        return None
    branded_sku, gv_suffix, unbranded_sku = match.groups()
    return resolve_model(branded_sku or unbranded_sku or f"H{gv_suffix}")


def discovery_model_from_ble_name(name: str) -> str | None:
    """Identify a candidate for automatic setup from its advertised name."""
    if not name:
        return None
    if match := _BRANDED_NAME.fullmatch(name.rstrip("_")):
        return resolve_model(match[1])
    if name.startswith("GVH"):
        sku, separator, suffix = name[2:].partition("_")
        if separator:
            return resolve_model(sku) if _GVH_SUFFIX.fullmatch(suffix) else None
        if len(name) >= _COMPACT_GVH_MIN_LENGTH:
            return resolve_model(sku[:5])
    elif name.startswith("GV") and len(name) >= _COMPACT_GV_MIN_LENGTH:
        return resolve_model(f"H{name[2:6]}")
    return None
