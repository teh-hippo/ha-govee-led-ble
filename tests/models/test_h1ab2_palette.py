"""Palette restrictions for H1AB2."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import frames
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H1AB2"])


@pytest.mark.parametrize("variant", [0, 2])
def test_blinking_remains_available_in_both_editors(variant: int) -> None:
    pair = {"family": 2, "variant": variant}
    for effect in (
        {"kind": "palette", **pair},
        {"kind": "palette_combined", "effects": [pair, {"family": 0, "variant": 0}]},
    ):
        intent = compile_content(MODEL, {**effect, "speed": 50, "palette": [[1, 2, 3]]}, diy_code=37).intent
        assert frames(MODEL, intent)[-1][:5] == bytes.fromhex("33 05 0a 25 00")


@pytest.mark.parametrize(("family", "variant"), [(2, 1), (4, 6), (4, 7), (4, 8), (10, 0)])
def test_h1ab2_excludes_unlisted_styles(family, variant) -> None:
    pair = {"family": family, "variant": variant}
    for effect in (
        {"kind": "palette", **pair},
        {"kind": "palette_combined", "effects": [pair, {"family": 0, "variant": 0}]},
    ):
        with pytest.raises(EffectError):
            compile_content(MODEL, {**effect, "speed": 50, "palette": [[1, 2, 3]]}, diy_code=37)
