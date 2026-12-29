"""Each lamp states how far its scenes may be edited, and an edited scene never replaces the original."""

import json
from collections.abc import Iterator
from copy import deepcopy
from functools import cache
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.defaults import Defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import NATIVE_KINDS, SCENE_LAYERED_KIND, SCENE_PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.scenes import (
    catalogue_content,
    contents_edited,
    encode,
    palette_choices,
)
from custom_components.ha_govee_led_ble.models.catalogue import Scene
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind
from custom_components.ha_govee_led_ble.runtime.intents import frames
from tests.identified import resolve_for

RED = [255, 0, 0]
BULB = resolve_for(MODELS["H6006"])
STRIP = resolve_for(MODELS["H6072"])


@cache
def _uploads(sku: str) -> list[tuple[Resolved, Scene, dict[str, Any]]]:
    """Every scene that some identity of the lamp takes as an upload, once each."""
    found = {}
    for model in MODELS[sku].variants:
        if (scenes := model.scenes) is None:
            continue
        for scene in scenes.by_name.values():
            if scene.template not in found and scenes.accepts(scene) and not scenes.by_selector(scene):
                found[scene.template] = (model, scene, catalogue_content(model, scene))
    return list(found.values())


def _contents(sku: str, kind: str) -> Iterator[tuple[Resolved, Scene, dict[str, Any]]]:
    return ((model, scene, deepcopy(content)) for model, scene, content in _uploads(sku) if content["kind"] == kind)


def _first(model: Resolved, layout: int) -> tuple[Scene, dict[str, Any]]:
    assert model.scenes is not None
    for scene in model.scenes.by_name.values():
        content = catalogue_content(model, scene)
        if content["kind"] == SCENE_PALETTE_KIND and content["layout"] == layout:
            return scene, content
    raise AssertionError("no such scene")


@pytest.mark.parametrize("sku", MODELS)
def test_a_lamp_allows_as_many_colours_as_its_own_palette_scenes_hold(sku) -> None:
    counts = set()
    for model, scene, content in _contents(sku, SCENE_PALETTE_KIND):
        assert encode(model, content, scene) == scene.param
        choices = palette_choices(model, scene)
        assert choices is not None
        if content["layout"]:
            assert choices == {"fewest": len(content["steps"]), "most": len(content["steps"])}
        else:
            counts.add(len(content["palette"]))
    stated = {m.scenes.palette_colours for m in MODELS[sku].variants if m.scenes} - {None}
    assert stated == ({(min(counts), max(counts))} if counts else set())


@pytest.mark.parametrize("sku", MODELS)
def test_a_lamp_allows_as_many_layers_as_its_own_layered_scenes_hold(sku) -> None:
    layered = [content["layers"] for _model, _scene, content in _contents(sku, SCENE_LAYERED_KIND)]
    held = {
        (
            max(map(len, layered)),
            max(len(layer["palette"]) for layers in layered for layer in layers),
            max(len(layer["brightness_patterns"]) for layers in layered for layer in layers),
        )
        for _ in layered[:1]
    }
    limits = [m.layer_limits for m in MODELS[sku].variants if m.layer_limits]
    scenes = [limit.scenes for limit in limits if limit.scenes]
    assert {(counts.layers, counts.colours, counts.brightness_patterns) for counts in scenes} == held
    editor = any(EffectKind.LAYERED in model.effects for model in MODELS[sku].variants)
    assert any(limit.effects for limit in limits) is editor


def test_a_palette_scene_takes_new_colours_within_the_lamps_range() -> None:
    scene, content = _first(BULB, 0)
    edited = {**content, "palette": [RED] * 10}
    assert catalogue_content(BULB, scene, encode(BULB, edited, scene))["palette"] == edited["palette"]
    assert frames(BULB, compile_content(BULB, edited).intent) != frames(BULB, compile_content(BULB, content).intent)
    for count in (0, 11):
        with pytest.raises(EffectError, match="1 to 10 colours"):
            encode(BULB, {**content, "palette": [RED] * count}, scene)


def test_a_scene_with_a_colour_in_each_step_keeps_its_steps_and_white_channels() -> None:
    scene, content = _first(BULB, 1)
    edited = deepcopy(content)
    for step in edited["steps"]:
        step["inline_colour"] = RED
    assert catalogue_content(BULB, scene, encode(BULB, edited, scene)) == edited
    with pytest.raises(EffectError, match="only a scene's colours"):
        encode(BULB, {**edited, "steps": edited["steps"][:-1]}, scene)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"brightness_flag": None}, "only a scene's colours"),
        ({"layout": 1}, "only a scene's colours"),
        ({"padding_len": 9}, "only a scene's colours"),
        ({"steps": [None]}, "only a scene's colours"),
        ({"steps": []}, "only a scene's colours"),
        ({"palette": "red"}, "palette must be a sequence"),
        ({"palette": [None]}, "scene colour"),
    ],
)
def test_nothing_but_the_colours_can_change(change, reason) -> None:
    scene, content = _first(BULB, 0)
    with pytest.raises(EffectError, match=reason):
        encode(BULB, {**content, **change}, scene)


def test_a_layered_scene_grows_to_its_lamps_largest_and_no_further() -> None:
    model, _scene, content = next(
        found
        for found in _contents("H6072", SCENE_LAYERED_KIND)
        if max(len(layer["palette"]) for layer in found[2]["layers"]) < 16
    )
    content["layers"][0]["palette"] = [RED] * 16
    compile_content(model, content)
    content["layers"][0]["palette"].append(RED)
    with pytest.raises(EffectError, match="at most 16 colours"):
        compile_content(model, content)


@pytest.mark.parametrize("sku", MODELS)
def test_a_scene_studio_sends_back_untouched_is_not_an_edit(sku) -> None:
    for kind in (SCENE_PALETTE_KIND, SCENE_LAYERED_KIND, *NATIVE_KINDS):
        for model, scene, content in _contents(sku, kind):
            assert not contents_edited(model, json.loads(json.dumps(content)), scene)


async def test_only_a_scenes_settings_become_its_default(hass) -> None:
    defaults = Defaults(hass)
    await defaults.load()
    scene, content = _first(BULB, 0)
    assert scene.template is not None
    with pytest.raises(EffectError, match="saved as a new scene"):
        await defaults.set_scene("lamp", BULB, *scene.template, {**content, "palette": [RED]}, "now")
    assert defaults.scene("lamp", *scene.template) is None
    shifted, colours = _first(STRIP, 0)
    assert shifted.template is not None and STRIP.scenes is not None and STRIP.scenes.recolouring is not None
    offset = STRIP.scenes.recolouring.offsets[1]
    assert await defaults.set_scene("lamp", STRIP, *shifted.template, {**colours, "colour_offset": offset}, "now")
