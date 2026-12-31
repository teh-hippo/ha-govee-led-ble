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
    # Nothing has been seen from the lamp yet.
    ("product", "Product.resolve", "sends_more_sections"): "False",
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


PACKAGE = SHARED.parent
# The only numbers the code that talks to lamps may hold.  One that a lamp could differ on is stated by the lamp.
RUNTIME_NUMBERS = {
    # How this integration treats Bluetooth and Home Assistant, whatever the lamp.
    "DISCONNECT_TIMEOUT",
    "GATT_TIMEOUT",
    "MAX_CONSECUTIVE_MISSES",
    "PROTOCOL_ID_WAIT",
    "VALIDATION_CONNECT_TIMEOUT",
    "_CONFIRMATION_ATTEMPTS",
    "_CONNECTIONS",
    "_LIMIT",
    "_LONGEST_RETRY",
    "_RESENDS",
    "_RESEND_INTERVAL",
    "_STALE_CODES",
    # How a message is laid out.
    "_SECTION_SLOT",
    "_STATUS_BYTES",
    "_VERSION_TRIM",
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


def _numbers(tree: ast.Module) -> Iterator[str]:
    for item in tree.body:
        if isinstance(item, ast.Assign | ast.AnnAssign) and item.value is not None:
            targets = item.targets if isinstance(item, ast.Assign) else [item.target]
            if any(type(part.value) in (int, float) for part in ast.walk(item.value) if isinstance(part, ast.Constant)):
                yield from (part.id for each in targets for part in ast.walk(each) if isinstance(part, ast.Name))


def test_runtime_holds_no_number_a_lamp_could_differ_on() -> None:
    paths = (*(PACKAGE / "runtime").rglob("*.py"), PACKAGE / "coordinator.py")
    found = {name for path in paths for name in _numbers(ast.parse(path.read_text()))}
    assert found - {"_LOGGER"} == RUNTIME_NUMBERS, "if a lamp could need another value, the lamp states it"
