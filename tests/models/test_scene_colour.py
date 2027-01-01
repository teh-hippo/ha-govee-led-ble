"""The colour shift on catalogue scenes, and every catalogue scene as Studio and the lamp's lists take it."""

import json
from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from types import SimpleNamespace
from typing import cast

import pytest
from homeassistant.config_entries import ConfigEntry

from custom_components.ha_govee_led_ble.effects import scenes as scene_content
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import NATIVE_KINDS
from custom_components.ha_govee_led_ble.models.catalogue import Scene, SceneType
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.lamp_presets import PresetEdit
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.writers.recolour import RGB_SIZE
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.studio.websocket import scene_catalogue
from tests.identified import resolve_for
from tests.models.test_scene_groups import CONTROLLER
from tests.models.variants import variants

_TURN = 120


def _scenes(model: Resolved) -> Iterator[tuple[str, Scene]]:
    axis = model.scenes
    if axis is not None:
        yield from ((key, scene) for key, scene in axis.by_name.items() if axis.accepts(scene))


def _shiftable(model: Resolved, scene_type: SceneType | None = None) -> tuple[str, Scene]:
    """The first scene whose frames a shift changes."""
    return next(
        (key, scene)
        for key, scene in _scenes(model)
        if model.scene_recolour(scene) is not None
        and scene.scene_type is (scene_type or scene.scene_type)
        and intents.frames(model, intents.Scene(key, colour=_TURN)) != intents.frames(model, intents.Scene(key))
    )


def _lamp(scene_type: SceneType | None = None) -> Resolved:
    """A lamp that offers the shift on a scene of this type and takes edited scenes."""
    return next(
        model
        for _sku, model in variants()
        if model.scenes is not None
        and model.scenes.edited_start is not None
        and any(
            model.scene_recolour(scene) is not None and scene.scene_type is (scene_type or scene.scene_type)
            for _key, scene in _scenes(model)
        )
    )


def _scene_lamps() -> Iterator[tuple[str, Resolved]]:
    """One lamp for each distinct way a model takes its scenes."""
    seen: list[tuple[object, ...]] = []
    for sku, model in variants():
        if (way := (sku, model.scenes, model.commands, model.transfers)) not in seen:
            seen.append(way)
            yield sku, model


def test_studio_lists_the_scenes_of_every_lamp() -> None:
    for sku, model in variants():
        entry = cast(ConfigEntry, SimpleNamespace(runtime_data=SimpleNamespace(resolved=model)))
        listed = json.loads(json.dumps(scene_catalogue(entry)))
        assert listed["enabled"] == (model.scenes is not None), sku


def test_every_catalogue_scene_of_every_lamp_compiles_and_is_confirmed() -> None:
    for sku, model in _scene_lamps():
        for key, scene in _scenes(model):
            intent: intents.Intent = intents.Scene(key)
            if scene.template is not None:
                intent = compile_content(model, scene_content.catalogue_content(model, scene)).intent
            assert intents.frames(model, intent), (sku, key)
            assert intents.evidence(model, intent) is not None, (sku, key)


def test_a_shift_changes_only_colour_bytes() -> None:
    for sku, model in _scene_lamps():
        for key, scene in _scenes(model):
            if (recolour := model.scene_recolour(scene)) is None:
                continue
            found = recolour.find(scene.param)
            if found.pictures:  # a picture is encoded again whole
                continue
            shifted = recolour.shifted(scene.param, _TURN)
            written = {at + offset for at in found.turned for offset in range(RGB_SIZE)}
            written |= {at for at, _ in found.movements}  # a movement's flags are written out afresh
            assert len(shifted) == len(scene.param), (sku, key)
            assert {at for at, (a, b) in enumerate(zip(shifted, scene.param, strict=True)) if a != b} <= written, key


def test_a_native_scene_from_studio_content_starts_on_a_lamp_without_edited_scenes() -> None:
    model = resolve_for(MODELS["H60A6"])
    assert model.scenes is not None
    model = replace(
        model,
        declarations=tuple(replace(d, edited_start=None) if d is model.scenes else d for d in model.declarations),
    )
    assert model.scenes is not None and model.scenes.edited_start is None
    content = next(
        content
        for _key, scene in _scenes(model)
        if scene.scene_type is SceneType.NATIVE and scene.template is not None
        if (content := scene_content.catalogue_content(model, scene))["kind"] in NATIVE_KINDS
    )
    intent = compile_content(model, content).intent
    assert isinstance(intent, intents.NativeEffect) and intent.scene
    assert intents.frames(model, intent)[-1] == model.scenes.start(intent.code)


def test_every_body_format_of_every_lamp_sends_its_shift() -> None:
    """One shifted scene of each format, through the lamp's own writers, both as a scene and from Studio's content."""
    seen = set()
    for sku, model in variants():
        for key, scene in _scenes(model):
            form = (sku, scene.scene_type, scene.native_family)
            if form in seen or model.scene_recolour(scene) is None:
                continue
            plain, shifted = (intents.frames(model, intents.Scene(key, colour=turn)) for turn in (0, _TURN))
            if plain == shifted:  # its colours are greys
                continue
            seen.add(form)
            content = scene_content.catalogue_content(model, scene, colour=_TURN)
            assert intents.frames(model, compile_content(model, content).intent) == shifted, (sku, key)
            assert shifted[-1] == plain[-1], (sku, key)
    assert {scene_type for _sku, scene_type, _family in seen} >= {
        SceneType.PALETTE,
        SceneType.LAYERED,
        SceneType.NATIVE,
        SceneType.COMPOSE,
    }


def test_a_scene_request_refuses_a_shift_the_scene_does_not_offer() -> None:
    model = _lamp()
    key, _scene = _shiftable(model)
    with pytest.raises(ValueError, match="no scene colour shift of 7"):
        intents.frames(model, intents.Scene(key, colour=7))
    still = next(key for key, scene in _scenes(model) if model.scene_recolour(scene) is None)
    with pytest.raises(ValueError, match="offers no colour shift"):
        intents.frames(model, intents.Scene(still, colour=_TURN))
    without = next(model for _sku, model in variants() if model.scenes is not None and model.scenes.recolouring is None)
    with pytest.raises(ValueError, match="no scene colour shift"):
        intents.frames(without, intents.Scene(next(_scenes(without))[0], colour=_TURN))


def test_content_names_a_shift_only_away_from_the_start_and_refuses_one_not_offered() -> None:
    model = _lamp()
    assert model.scenes is not None and model.scenes.recolouring is not None
    offered = model.scenes.recolouring
    key, scene = _shiftable(model)
    plain = scene_content.catalogue_content(model, scene)
    assert scene_content.catalogue_content(model, scene, colour=offered.start) == plain
    assert scene_content.catalogue_content(model, scene, colour=_TURN) == plain | {"colour_offset": _TURN}
    for refused in (offered.offsets.stop, -1, True):
        with pytest.raises(EffectError, match="does not offer this colour shift"):
            compile_content(model, plain | {"colour_offset": refused})
    assert intents.frames(model, intents.Scene(key, colour=offered.start)) == intents.frames(model, intents.Scene(key))


def test_nothing_is_offered_without_a_shift_for_type_0_or_black_and_white_scenes() -> None:
    model = _lamp(SceneType.PALETTE)
    key, scene = _shiftable(model, SceneType.PALETTE)
    assert scene_content.colour_choices(model, scene) is not None
    one_step_of_white = bytes((0x13, 1, 0, 0, 0, 0, 0, 255, 255, 255))
    assert scene_content.colour_choices(model, replace(scene, param=one_step_of_white)) is None
    assert scene_content.colour_choices(model, replace(scene, scene_type=SceneType.PLAIN, param=b"")) is None
    without = next(model for _sku, model in variants() if model.scenes is not None and model.scenes.recolouring is None)
    for key, scene in _scenes(without):
        assert scene_content.colour_choices(without, scene) is None, key
    content = scene_content.catalogue_content(without, next(s for _k, s in _scenes(without) if s.template))
    with pytest.raises(EffectError, match="offers no colour shift"):
        compile_content(without, content | {"colour_offset": _TURN})


def test_a_lamp_preset_keeps_the_saved_colour_shift() -> None:
    model = resolve_for(MODELS["H61F5"])
    assert model.device_presets is not None
    key, scene = _shiftable(model)

    def sent(colour: int | None) -> list[bytes]:
        saved = intents.Scene(key, colour=colour)
        edit = PresetEdit(scene=scene.label)
        white = KelvinRange(2700, 6500, palette_aliases=False)
        stored = partial(intents.preset_scene, model, saved=saved)
        return edit.prepare(model.device_presets, (), white, None, 3, stored)[1]

    plain, shifted = (
        intents.preset_scene(model, key),
        intents.preset_scene(model, key, intents.Scene(key, colour=_TURN)),
    )
    assert plain.upload is not None and shifted.upload is not None
    assert plain.upload.body != shifted.upload.body
    assert sent(_TURN) != sent(None)


def test_a_scene_group_keeps_the_saved_colour_shift() -> None:
    model = replace(CONTROLLER, scene_groups=((10, False),))
    key, _scene = _shiftable(model)
    plain = intents.frames(model, intents.SceneGroups((key,)))
    shifted = intents.frames(model, intents.SceneGroups((key,), saved=(intents.Scene(key, colour=_TURN),)))
    assert shifted != plain and len(shifted) == len(plain)


def test_an_edited_native_scene_takes_a_shift_only_where_its_family_has_one(monkeypatch) -> None:
    model, intent = next(
        (model, intent)
        for _sku, model in variants()
        for _key, scene in _scenes(model)
        if model.scene_recolour(scene) is not None and scene.scene_type is SceneType.NATIVE
        if (content := scene_content.catalogue_content(model, scene, colour=_TURN))["kind"] in NATIVE_KINDS
        if isinstance(intent := compile_content(model, content).intent, intents.NativeEffect)
    )
    assert intents.frames(model, intent) != intents.frames(model, replace(intent, colour=None))
    with pytest.raises(ValueError, match="only a catalogue scene"):
        intents.frames(model, replace(intent, scene=False))
    families = dict(model.native_families)
    families[intent.family] = replace(families[intent.family], recolour=None)
    monkeypatch.setattr(Resolved, "native_families", families)
    with pytest.raises(ValueError, match="offers no colour shift"):
        intents.frames(model, intent)
