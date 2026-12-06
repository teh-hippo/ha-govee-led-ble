"""Saved-effect content that would set protocol bits outside its own fields, or settings its model lacks, is refused."""

import copy
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h617a import MODEL
from custom_components.ha_govee_led_ble.models.h6199 import MODEL as H6199
from custom_components.ha_govee_led_ble.models.vocab import BlankScreenPolicy, EffectKind
from custom_components.ha_govee_led_ble.runtime.intents import BlankScreen, VideoIntent
from tests.rules import apply_rules

FIXED_CODE = 7

ADVANCED = "template:native-diy:501"


@pytest.mark.parametrize("extensions", [0x80, 0x01])
def test_distribution_extensions_cannot_set_direction_or_method(extensions: int) -> None:
    facts = studio(MODEL.folder)
    assert facts is not None
    content = copy.deepcopy(next(t["content"] for t in facts["catalogue"]["templates"] if t["id"] == ADVANCED))
    content["layers"][0]["distribution"]["extensions"] = extensions

    with pytest.raises(EffectError, match="extensions"):
        compile_content(MODEL, content, diy_code=0)


H6199_FACTS = studio(H6199.folder)
assert H6199_FACTS is not None
MOVIE = next(t["content"] for t in H6199_FACTS["catalogue"]["templates"] if t["id"] == "template:video:movie")


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        pytest.param({"hdmi_input": 1}, "no video setting hdmi_input", id="another-lamp-setting"),
        pytest.param({"white_balance_position": 21}, "white_balance_position", id="off-the-scale"),
        pytest.param({"relative_brightness": {"left": 100}}, "top", id="missing-edge"),
        pytest.param({"blank_screen": None, "blank_screen_detection": 1}, "needs blank_screen", id="orphan-policy"),
        pytest.param({"sound_effects": 1}, "true or false", id="not-a-flag"),
    ],
)
def test_a_video_profile_outside_the_model_is_refused(change: dict[str, object], refusal: str) -> None:
    with pytest.raises(EffectError, match=refusal):
        compile_content(H6199, {**MOVIE, **change})


def test_a_video_profile_keeps_its_own_blank_screen_policy() -> None:
    policy = {
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": 5,
        "blank_screen_same_tone_duration_seconds": 60,
    }
    intent = compile_content(H6199, {**MOVIE, "blank_screen": True, **policy}).intent
    assert isinstance(intent, VideoIntent)
    assert BlankScreen(True, BlankScreenPolicy(1, 5, 60)) in intent.settings


def test_a_route_that_fixes_its_start_code_is_what_the_record_expects() -> None:
    early = apply_rules(H6199, "1.06.01", "1.00.05", (1, 1), wifi_firmware="1.00.30", wifi_hardware="1.03.00")
    fixed = replace(early.effects[EffectKind.PALETTE], code=FIXED_CODE)  # a lamp that starts every such effect alike
    model = replace(early, effects={**early.effects, EffectKind.PALETTE: fixed})
    facts = studio(H6199.folder)
    assert facts is not None
    template = next(t["content"] for t in facts["catalogue"]["templates"] if t["content"]["kind"] == "palette_diy")

    compiled = compile_content(model, template, diy_code=FIXED_CODE + 1)

    assert compiled.signature == f"{fixed.start.value}:{FIXED_CODE}"
