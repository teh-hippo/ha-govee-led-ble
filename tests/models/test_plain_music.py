"""Older strips' Spectrum and Rolling have no automatic colour: they take one fixed colour, red until chosen."""

import pytest

from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.studio.projection import catalogue

RED = [255, 0, 0]


@pytest.mark.parametrize("sku", ["H6102", "H6117", "H6127"])
@pytest.mark.parametrize("slug", ["spectrum", "rolling"])
def test_studio_offers_automatic_only_where_the_strip_has_it(sku, slug) -> None:
    offered = set()
    for model in MODELS[sku].variants:
        if model.music is None:
            continue
        mode = next(mode for mode in model.music.modes if mode.slug == slug)
        fixed = "auto" not in mode.colour_modes
        settings = catalogue(model)["music"]["settings"][slug]
        assert settings.get("colour_fixed", False) is fixed
        assert music_template(model, slug)["colour"] == (RED if fixed else None)
        offered.add(fixed)
    assert offered == {True, False}
