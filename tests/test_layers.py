"""Imports only point downward through the layers (architecture §2)."""

import ast
import sys
from pathlib import Path

from custom_components.ha_govee_led_ble.models.registry import MODELS

PACKAGE = Path(__file__).parents[1] / "custom_components" / "ha_govee_led_ble"
TESTS = Path(__file__).parent
# Lowest first; the integration root and studio/ are the HA layer, above them all.
LAYERS = ("protocol", "models", "runtime", "effects")
HA = len(LAYERS)
SHIPPED_SKUS = tuple(MODELS)
INTERNAL_PACKAGE = ("custom_components", "ha_govee_led_ble")


def _layer(parts: tuple[str, ...]) -> int:
    return LAYERS.index(parts[0]) if parts and parts[0] in LAYERS else HA


def _resolved_imports(path: Path) -> set[tuple[str, ...]]:
    here = path.relative_to(PACKAGE).parent.parts
    found: set[tuple[str, ...]] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(tuple(alias.name.split(".")) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = here[: len(here) - node.level + 1]
                parts = (*base, *(node.module or "").split(".")) if node.module else base
            else:
                parts = tuple((node.module or "").split("."))
                if parts[: len(INTERNAL_PACKAGE)] == INTERNAL_PACKAGE:
                    parts = parts[len(INTERNAL_PACKAGE) :]
            found.add(parts)
    return {parts for parts in found if parts}


SOURCES = sorted(p for p in PACKAGE.rglob("*.py") if "generated" not in p.parts)


def _upward(path: Path) -> list[str]:
    own = _layer(path.relative_to(PACKAGE).parts[:-1])
    return sorted(".".join(parts) for parts in _resolved_imports(path) if parts[0] in LAYERS and _layer(parts) > own)


def test_imports_point_downward() -> None:
    upward = {str(path.relative_to(PACKAGE)): found for path in SOURCES if (found := _upward(path))}
    assert not upward, f"imports from a higher layer: {upward}"


def test_models_import_only_data_and_protocol_dependencies() -> None:
    model_files = [path for path in SOURCES if path.relative_to(PACKAGE).parts[0] == "models"]
    invalid: list[tuple[str, object]] = []
    for path in model_files:
        modules = _resolved_imports(path)
        relative = path.relative_to(PACKAGE)
        if len(relative.parts) == 3 and relative.name == "__init__.py":
            if modules != {("models", "vocab")}:
                invalid.append((str(relative), sorted(".".join(module) for module in modules)))
            continue
        invalid.extend(
            (str(relative), ".".join(module))
            for module in modules
            if module[0] not in sys.stdlib_module_names and module[0] not in {"models", "protocol"}
        )
    assert not invalid, f"models import outside stdlib, protocol or models: {invalid}"


def test_shipped_skus_live_only_in_model_tests() -> None:
    leaks = [
        (str(path.relative_to(TESTS)), line_number, sku)
        for path in TESTS.rglob("*.py")
        if path != Path(__file__) and "models" not in path.relative_to(TESTS).parts
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        for sku in SHIPPED_SKUS
        if sku.casefold() in line.casefold()
    ]
    leaks.extend(
        (str(path.relative_to(TESTS)), 0, sku)
        for path in TESTS.rglob("*")
        if path.is_file()
        and "fixtures" in path.relative_to(TESTS).parts
        and "models" not in path.relative_to(TESTS).parts
        for sku in SHIPPED_SKUS
        if sku.casefold() in path.name.casefold()
    )
    assert not leaks, f"shipped SKUs belong in tests/models: {leaks}"
