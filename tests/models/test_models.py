"""Generic consistency over every model in models/."""

import json
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.check import check, models
from custom_components.ha_govee_led_ble.models.vocab import Model, Read, effective
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.writers import standard_queries
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, Query, Scene, frames

MODELS = models()


def test_models_found() -> None:
    assert MODELS


def test_discovery_matchers_name_exactly_the_registered_models() -> None:
    manifest = json.loads((Path(registry.__file__).parents[1] / "manifest.json").read_text(encoding="utf-8"))
    # A name the matcher accepts: "H617A_*" takes a bare suffix, the other forms an underscore-led one.
    names = [
        m["local_name"].replace("*", "1A2B" if m["local_name"].endswith("_*") else "_1A2B")
        for m in manifest["bluetooth"]
    ]
    assert {registry.model_from_ble_name(name) for name in names} == {model.sku for model in MODELS}


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_model_is_consistent(model: Model) -> None:
    assert check(model) == []


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_every_declared_scene_mode_and_read_builds(model: Model) -> None:
    for revision in (None, *model.revisions):
        axis = effective(model, revision).scenes
        if axis is None:
            continue
        for key, scene in scenes(axis.catalogue).items():
            if scene.scene_type != 2 or scene.command_version in axis.command_versions:
                assert frames(model, revision, Scene(key))
    for mode in model.music.modes if model.music else ():
        assert frames(model, None, MusicIntent(mode.slug))
    for read in model.status.reads - {Read.SEGMENTS}:
        assert frames(model, None, Query(read))


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.sku)
def test_schema_refuses_unlisted_queries(model: Model) -> None:
    for read in set(Read) - model.status.reads - {Read.SEGMENTS, Read.LIGHT_COUNT}:
        with pytest.raises(RefusedFrameError):
            guard(model.schema, [standard_queries.query(read.value)])
