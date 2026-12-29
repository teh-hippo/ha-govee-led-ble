"""Shared declarations may leave a feature out, but never choose behaviour for a lamp."""

import ast
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models import product

SHARED = Path(product.__file__).parent
NOT_OFFERED = {"None", "()", "frozenset()", "dict", "b''", "MappingProxyType({})"}
# Defaults that describe shared code itself.  A choice between lamps never belongs here.
SHARED_FACTS = {
    # The shared timing every lamp gets until its identity is known.
    *(("Pacing", name) for name in ("reply", "read", "idle_release", "hold_poll", "state_poll", "segment_poll")),
    ("Pacing", "handshake"),
    # Field names shared by every reply of that kind.
    ("PaletteMenu", "name"),
    ("SectionReport", "name"),
    ("ModeReport", "name"),
    ("MusicReport", "name"),
    # Zero bytes and unused fields of the shared layer format.
    ("LayeredDistributionSpec", "unknown_extensions"),
    ("LayeredMovementSpec", "unknown_high"),
    ("LayeredMovementSpec", "unknown_middle"),
    ("LayeredLayerSpec", "brightness_algorithm"),
    ("LayeredLayerSpec", "unknown_type_high"),
    ("LayeredLayerSpec", "unknown_type_low"),
    *(("preset_layer", name) for name in ("priority", "distribution", "area", "brightness_gradient")),
    ("preset_layer", "selected_movement"),
    ("preset_layer", "overall_movement"),
    # A step, bound or empty value that is not there unless a lamp states it.
    ("EffectRoute", "upload_destination"),
    ("EffectRoute", "confirm_start"),
    ("__call__", "numbered"),
    ("__call__", "confirm_start"),
    ("Geometry", "fit_layered"),
    *(("MusicParameterSpec", name) for name in ("minimum", "maximum", "allow_none")),
    # The wire form named by the route or mode; the few that differ have their own.
    ("EffectRoute", "upload_reply"),
    ("MusicMode", "upload"),
    # What was observed, not what a lamp is.
    ("Advertised", "name"),
    ("Advertised", "settled"),
    ("InlineMusicObservation", "complete"),
    ("InlineMusicObservation", "style"),
    ("Reading", "confirms_mode"),
    ("Reading", "shown_only"),
    ("Scene", "scene_format"),
    ("_page_query", "page"),
}


def _default(value: ast.expr) -> str:
    if isinstance(value, ast.Call) and ast.unparse(value.func) == "field":
        stated = {keyword.arg: keyword.value for keyword in value.keywords}
        found = stated.get("default") or stated.get("default_factory")
        return ast.unparse(found) if found else "None"
    return ast.unparse(value)


def _defaults(node: ast.AST) -> Iterator[tuple[str, ast.expr]]:
    if isinstance(node, ast.FunctionDef):
        positional = [*node.args.posonlyargs, *node.args.args]
        first = len(positional) - len(node.args.defaults)
        yield from ((arg.arg, value) for arg, value in zip(positional[first:], node.args.defaults, strict=True))
        pairs = zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
        yield from ((arg.arg, value) for arg, value in pairs if value is not None)
    elif isinstance(node, ast.ClassDef):
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and item.value and "ClassVar" not in ast.unparse(item.annotation):
                yield ast.unparse(item.target), item.value


def test_shared_declarations_never_choose_for_a_lamp() -> None:
    found = {
        (node.name, name)
        for path in SHARED.glob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.FunctionDef | ast.ClassDef)
        for name, value in _defaults(node)
        if _default(value) not in NOT_OFFERED
    }
    assert found == SHARED_FACTS, "a lamp must state its own choice; only leave out what it does not offer"
