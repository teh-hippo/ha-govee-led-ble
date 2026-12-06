"""Imports only point downward through the layers (architecture §2)."""

import ast
from pathlib import Path

PACKAGE = Path(__file__).parents[1] / "custom_components" / "ha_govee_led_ble"
# Lowest first; the integration root and studio/ are the HA layer, above them all.
LAYERS = ("protocol", "models", "runtime", "effects")
HA = len(LAYERS)


def _layer(parts: tuple[str, ...]) -> int:
    return LAYERS.index(parts[0]) if parts and parts[0] in LAYERS else HA


def _imported(path: Path) -> set[tuple[str, ...]]:
    """Each package-internal module this file imports, as parts below the package."""
    here = path.relative_to(PACKAGE).parent.parts
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = here[: len(here) - node.level + 1]
            found.add((*base, *(node.module or "").split(".")) if node.module else base)
    return {parts for parts in found if parts}


SOURCES = sorted(p for p in PACKAGE.rglob("*.py") if "generated" not in p.parts)


def _upward(path: Path) -> list[str]:
    own = _layer(path.relative_to(PACKAGE).parts[:-1])
    return sorted(".".join(parts) for parts in _imported(path) if _layer(parts) > own)


def test_imports_point_downward() -> None:
    upward = {str(path.relative_to(PACKAGE)): found for path in SOURCES if (found := _upward(path))}
    assert not upward, f"imports from a higher layer: {upward}"
