from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import frames


def _at(firmware: str) -> Resolved:
    return MODELS["H70C2"].resolve(firmware=firmware, hardware="1.00.00", protocol="1/1")


def test_extended_music_modes_start_at_firmware_1_00_09() -> None:
    before_model = _at("1.00.08")
    after_model = _at("1.00.09")
    assert before_model.music is not None and after_model.music is not None
    before = {mode.slug for mode in before_model.music.modes}
    after = {mode.slug for mode in after_model.music.modes}

    assert "sprawl" not in before and "graffiti" not in before
    assert {"sprawl", "graffiti"} <= after


def test_extended_palette_families_start_at_firmware_1_00_14() -> None:
    before_model = _at("1.00.13")
    after_model = _at("1.00.14")
    assert before_model.palette is not None and after_model.palette is not None
    before = {family.code for family in before_model.palette.families}
    after = {family.code: family for family in after_model.palette.families}

    assert not {138, 139, 140} & before
    assert {138, 139, 140} <= after.keys()
    assert (after[140].layout, after[140].tail) == ("strike", (20, 80))


def test_extended_palette_families_compile_for_h70c2() -> None:
    model = _at("1.00.14")

    for family, variant in ((138, 9), (139, 10), (140, 0)):
        content = {
            "kind": PALETTE_KIND,
            "family": family,
            "variant": variant,
            "speed": 50,
            "palette": [[255, 0, 0]],
        }
        assert frames(model, compile_content(model, content, diy_code=37).intent)[-1][:5] == bytes.fromhex("33050a2500")
