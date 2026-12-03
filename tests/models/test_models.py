"""Generic consistency over every model in models/."""

import pytest

from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.check import check, models
from custom_components.ha_govee_led_ble.models.vocab import Model, Read, effective
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.writers import standard_queries
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, Query, Scene, frames

MODELS = models()


def test_models_found() -> None:
    assert MODELS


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
