"""Shared declarations may leave a feature out, but never choose behaviour for a lamp."""

import ast
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models import product

SHARED = Path(product.__file__).parent
NOT_OFFERED = {"None", "()", "frozenset()", "dict", "b''", "MappingProxyType({})"}
# Defaults that describe shared code itself, by module, owner and field.  A choice between lamps never belongs here.
SHARED_FACTS: dict[tuple[str, str, str], str] = {
    # What was observed or asked, not what a lamp is.
    ("catalogue", "Scene", "scene_format"): "0",
    ("identity", "Advertised", "name"): "''",
    ("identity", "Advertised", "settled"): "False",
    ("music_replies", "InlineMusicObservation", "complete"): "True",
    ("music_replies", "InlineMusicObservation", "style"): "0",
    ("preset_list", "_page_query", "page"): "0",
    ("static_colour", "Reading", "confirms_mode"): "True",
    ("static_colour", "Reading", "shown_only"): "False",
    # A step or bound that is not there unless a lamp states it.
    ("effects", "EffectRoute", "upload_destination"): "False",
    ("effects", "EffectRoute", "confirm_start"): "False",
    ("music", "MusicParameterSpec", "minimum"): "0",
    ("music", "MusicParameterSpec", "maximum"): "0",
    ("music", "MusicParameterSpec", "allow_none"): "False",
    ("product", "Upload.__call__", "numbered"): "False",
    ("product", "Upload.__call__", "confirm_start"): "False",
    ("product", "SlotUpload.__call__", "numbered"): "False",
    ("product", "SlotUpload.__call__", "confirm_start"): "False",
    # The wire form named by the route or mode; the few that differ have their own.
    ("effects", "EffectRoute", "upload_reply"): "'status'",
    ("music", "MusicMode", "upload"): "effect_bodies.music_body",
    # A layer part that a pattern does not use is zero in the shared layer format.
    ("layered_presets", "LayeredDistributionSpec", "unknown_extensions"): "0",
    ("layered_presets", "LayeredMovementSpec", "unknown_high"): "0",
    ("layered_presets", "LayeredMovementSpec", "unknown_middle"): "0",
    ("layered_presets", "LayeredLayerSpec", "brightness_algorithm"): "0",
    ("layered_presets", "LayeredLayerSpec", "unknown_type_high"): "0",
    ("layered_presets", "LayeredLayerSpec", "unknown_type_low"): "0",
    ("layered_presets", "preset_layer", "priority"): "0",
    ("layered_presets", "preset_layer", "distribution"): "(False, 0)",
    ("layered_presets", "preset_layer", "area"): "(0, 0)",
    ("layered_presets", "preset_layer", "brightness_gradient"): "False",
    ("layered_presets", "preset_layer", "selected_movement"): "_NO_MOVEMENT",
    ("layered_presets", "preset_layer", "overall_movement"): "_NO_MOVEMENT",
    # The name every reply of that kind goes by.
    ("product", "PaletteMenu", "name"): "'palettes'",
    ("product", "SectionReport", "name"): "'sections'",
    ("product", "ModeReport", "name"): "'mode'",
    ("product", "MusicReport", "name"): "'music'",
    # How this integration paces itself; a lamp states only what the reference does differently.
    ("status", "Pacing", "reply"): "6.0",
    ("status", "Pacing", "read"): "3.0",
    ("status", "Pacing", "idle_release"): "3.0",
    ("status", "Pacing", "hold_poll"): "2.0",
    ("status", "Pacing", "state_poll"): "15.0",
    ("status", "Pacing", "segment_poll"): "60.0",
    ("status", "Pacing", "handshake"): "6.0",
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
        for path in SHARED.glob("*.py")
        for owner, name, stated in _defaults(ast.parse(path.read_text()))
        if (value := _default(stated)) not in NOT_OFFERED
    }
    assert found == SHARED_FACTS, "a lamp must state its own choice; only leave out what it does not offer"
