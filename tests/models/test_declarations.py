"""Shared declarations may leave a feature out, but never choose behaviour for a lamp."""

import ast
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models import product

SHARED = Path(product.__file__).parent
WRITERS = SHARED.parent / "protocol" / "writers"
NOT_OFFERED = {"None", "()", "frozenset()", "list", "dict", "set", "b''", "MappingProxyType({})"}
# The only other defaults shared code may hold, by module, owner and field.  A choice between lamps never belongs here.
SHARED_FACTS: dict[tuple[str, str, str], str] = {
    # What was observed or asked, not what a lamp is.
    ("catalogue", "Scene", "scene_format"): "0",
    ("identity", "Advertised", "name"): "''",
    ("identity", "Advertised", "settled"): "False",
    ("preset_list", "_page_query", "page"): "0",
    # A layer part that a pattern does not use is zero in the shared layer format.
    ("layered_presets", "LayeredDistributionSpec", "unknown_extensions"): "0",
    ("layered_presets", "LayeredMovementSpec", "unknown_high"): "0",
    ("layered_presets", "LayeredMovementSpec", "unknown_middle"): "0",
    ("layered_presets", "LayeredLayerSpec", "unknown_type_high"): "0",
    ("layered_presets", "LayeredLayerSpec", "unknown_type_low"): "0",
    # The name every reply of that kind goes by.
    ("product", "BulkReport", "name"): "'bulk'",
    ("product", "CameraReport", "name"): "'camera_status'",
    ("product", "ModeReport", "name"): "'mode'",
    ("product", "MusicReport", "name"): "'music'",
    ("product", "PaletteMenu", "name"): "'palettes'",
    ("product", "SectionReport", "name"): "'sections'",
    # Where a scene body is being read, and how its next value is laid out.
    ("recolour", "Cursor.__init__", "at"): "0",
    ("recolour", "Cursor.word", "big"): "False",
    ("recolour", "Cursor.colour", "listed"): "True",
}


def _default(value: ast.expr) -> str:
    if isinstance(value, ast.Call) and ast.unparse(value.func) == "field":
        stated = {keyword.arg: keyword.value for keyword in value.keywords}
        found = stated.get("default") or stated.get("default_factory")
        return ast.unparse(found) if found else "None"
    return ast.unparse(value)


def _defaults(node: ast.AST, owner: str = "") -> Iterator[tuple[str, str, ast.expr]]:
    for child in ast.iter_child_nodes(node):
        name = owner
        if isinstance(child, ast.FunctionDef | ast.ClassDef):
            name = f"{owner}.{child.name}".lstrip(".")
        if isinstance(child, ast.FunctionDef):
            positional = [*child.args.posonlyargs, *child.args.args]
            first = len(positional) - len(child.args.defaults)
            pairs = [
                *zip(positional[first:], child.args.defaults, strict=True),
                *zip(child.args.kwonlyargs, child.args.kw_defaults, strict=True),
            ]
            yield from ((name, arg.arg, value) for arg, value in pairs if value is not None)
        elif isinstance(child, ast.ClassDef):
            for item in child.body:
                if isinstance(item, ast.AnnAssign) and item.value and "ClassVar" not in ast.unparse(item.annotation):
                    yield name, ast.unparse(item.target), item.value
        yield from _defaults(child, name)


def test_shared_declarations_never_choose_for_a_lamp() -> None:
    found = {
        (path.stem, owner, name): value
        for path in (*SHARED.glob("*.py"), *WRITERS.glob("*.py"))
        for owner, name, stated in _defaults(ast.parse(path.read_text()))
        if (value := _default(stated)) not in NOT_OFFERED
    }
    assert found == SHARED_FACTS, "a lamp must state its own choice; only leave out what it does not offer"
