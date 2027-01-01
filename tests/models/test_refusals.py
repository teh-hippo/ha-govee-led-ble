"""Changes a lamp's present state refuses: the control stays usable, and nothing is sent."""

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.refusals import BlockedError, allow
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.conftest import call
from tests.fake_lamp import ADDRESS
from tests.identified import resolve_for
from tests.studio_client import apply_custom_effect, saved

_ADDR = ADDRESS.replace(":", "").lower()
_WHITE = (255, 213, 161)  # 4000 K
_RED = (255, 0, 0)
# Every colour the lamps report or paint as a white, by its temperature.
_WHITES = {
    tuple(bytes.fromhex(rgb)): int(kelvin)
    for kelvin, pair in (
        item.split(":")
        for item in (
            "1000:ff3300/ff3800 1100:ff4500/ff4700 1200:ff5200/ff5300 1300:ff5d00 "
            "1400:ff6600/ff6500 1500:ff6f00/ff6d00 1600:ff7600/ff7300 1700:ff7c00/ff7900 "
            "1800:ff8200/ff7e00 1900:ff8700/ff8300 2000:ff8d0b/ff8912 2100:ff921d/ff8e21 "
            "2200:ff9829/ff932c 2300:ff9d33/ff9836 2400:ffa23c/ff9d3f 2500:ffa645/ffa148 "
            "2600:ffaa4d/ffa54f 2700:ffae54/ffa957 2800:ffb25b/ffad5e 2900:ffb662/ffb165 "
            "3000:ffb969/ffb46b 3100:ffbd6f/ffb872 3200:ffc076/ffbb78 3300:ffc37c/ffbe7e "
            "3400:ffc682/ffc184 3500:ffc987/ffc489 3600:ffcb8d/ffc78f 3700:ffce92/ffc994 "
            "3800:ffd097/ffcc99 3900:ffd39c/ffce9f 4000:ffd5a1/ffd1a3 4100:ffd7a6/ffd3a8 "
            "4200:ffd9ab/ffd5ad 4300:ffdbaf/ffd7b1 4400:ffddb4/ffd9b6 4500:ffdfb8/ffdbba "
            "4600:ffe1bc/ffddbe 4700:ffe2c0/ffdfc2 4800:ffe4c4/ffe1c6 4900:ffe5c8/ffe3ca "
            "5000:ffe7cc/ffe4ce 5100:ffe8d0/ffe6d2 5200:ffead3/ffe8d5 5300:ffebd7/ffe9d9 "
            "5400:ffedda/ffebdc 5500:ffeede/ffece0 5600:ffefe1/ffeee3 5700:fff0e4/ffefe6 "
            "5800:fff1e7/fff0e9 5900:fff3ea/fff2ec 6000:fff4ed/fff3ef 6100:fff5f0/fff4f2 "
            "6200:fff6f3/fff5f5 6300:fff7f7/fff6f8 6400:fff8f8/fff8fb 6500:fff9fb "
            "6600:fff9fd/fef9ff 6700:fefaff/fcf7ff 6800:fcf8ff/f9f6ff 6900:faf7ff "
            "7000:f7f5ff/f5f3ff 7100:f5f4ff/f3f2ff 7200:f3f3ff/f0f1ff 7300:f1f1ff "
            "7400:eff0ff/edefff 7500:eeefff/ebeeff 7600:eceeff/e9edff 7700:eaedff/e7ecff "
            "7800:e9ecff/e6ebff 7900:e7eaff/e4eaff 8000:e5e9ff/e3e9ff 8100:e4e9ff/e1e8ff "
            "8200:e3e8ff/e0e7ff 8300:e1e7ff/dee6ff 8400:e0e6ff/dde6ff 8500:dfe5ff/dce5ff "
            "8600:dde4ff/dae4ff 8700:dce3ff/d9e3ff 8800:dbe2ff/d8e3ff 8900:dae2ff/d7e2ff "
            "9000:d9e1ff/d6e1ff 9100:d8e0ff/d4e1ff 9200:d7dfff/d3e0ff 9300:d6dfff/d2dfff "
            "9400:d5deff/d1dfff 9500:d4ddff/d0deff 9600:d3ddff/cfdfff 9700:d2dcff/cfdcff "
            "9800:d1dcff/cedcff 9900:d0dbff/cdcdff 10000:cfdaff/ccdbff "
        ).split()
    )
    for rgb in pair.split("/")
}


def _colours(*shown: object):
    return lambda key: shown[key[1] - 1] if key[0] == "colour" else None


@pytest.mark.parametrize(
    ("sku", "shown", "picked", "refused"),
    [
        ("H612A", (4000, _WHITE), (1,), True),
        ("H612A", (4000, _RED), (1,), False),
        ("H612A", (2000, 2000), (1,), False),  # whites outside 2700 to 6500
        ("H6072", (_WHITE, _RED), (2,), True),
        ("H6076", (_WHITE, _RED), (2,), True),
        ("H6072", (_RED, _RED), (2,), False),
        ("H607C", (4000, 4000), (1,), True),
        ("H607C", (4000, 2700), (1,), False),
        ("H6020", (_WHITE, _WHITE), (1,), True),
        ("H6020", (_WHITE, _RED), (1,), False),
        ("H61E5", (_WHITE, _RED), (1,), True),
        ("H61E5", (_WHITE, _RED), (2,), False),
    ],
)
def test_segment_brightness_is_refused_on_white_as_each_lamp_does(sku, shown, picked, refused) -> None:
    model = resolve_for(MODELS[sku])
    every = (*shown, *([shown[-1]] * model.segments))[: model.segments]
    change = intents.SegmentBrightness(picked, 30)
    if refused:
        with pytest.raises(BlockedError):
            allow(model, [change], _colours(*every))
    else:
        allow(model, [change], _colours(*every))


@pytest.mark.parametrize("sku", ["H6020", "H6072", "H6076", "H607C", "H612A", "H61E5"])
def test_every_white_counts_as_white(sku) -> None:
    model = resolve_for(MODELS[sku])
    assert len(_WHITES) == 178
    for rgb, kelvin in _WHITES.items():
        held = _colours(*[rgb] * model.segments)
        change = [intents.SegmentBrightness((1,), 30)]
        if sku == "H612A" and not 2700 <= kelvin <= 6500:
            allow(model, change, held)
        else:
            with pytest.raises(BlockedError):
                allow(model, change, held)


@pytest.mark.parametrize("lamp", ["H6076"], indirect=True)
async def test_a_refused_brightness_sends_nothing_and_leaves_the_light_usable(hass, setup_entry, lamp) -> None:
    lamp.power = True
    await setup_entry("H6076")
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    await call(hass, main, color_temp_kelvin=4000)
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_brightness", domain=DOMAIN, segments=[1], brightness=30)
    assert error.value.translation_placeholders == {
        "reason": "Segment brightness can't be changed while any segment shows white."
    }
    assert not lamp.written
    assert hass.states.get(main).state == "on"


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
@pytest.mark.parametrize(("already", "level"), [(None, 50), (4000, 50), (4000, 30)])
async def test_restoring_a_white_and_brightness_to_h607c_is_never_refused(
    hass, setup_entry, lamp, already, level
) -> None:
    lamp.power, lamp.parts = True, [True, True]
    await setup_entry("H607C")
    registry = er.async_get(hass)
    main = registry.async_get_entity_id("light", DOMAIN, _ADDR)
    pole = registry.async_get_entity_id("light", DOMAIN, f"{_ADDR}_pole")
    assert main and pole
    await call(hass, main, **({"color_temp_kelvin": already, "brightness_pct": 50} if already else {"rgb_color": _RED}))
    # A part light is only on or off, so a scene carries no white or level to it.
    assert hass.states.get(pole).attributes["supported_color_modes"] == ["onoff"]
    lamp.written.clear()
    await call(hass, pole, color_temp_kelvin=4000, brightness_pct=level)
    assert not lamp.written
    await call(hass, main, color_temp_kelvin=4000, brightness_pct=level)
    sent = [bytes(item).hex()[:12] for item in lamp.written]
    assert sent.index(f"3304{level:02x}000000") < sent.index("33051501ffff")


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_segments_are_refused_only_where_every_one_is_on_a_part_that_is_off(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.parts = True, [True, False]
    await setup_entry("H607C")
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    lamp.written.clear()
    with pytest.raises(ServiceValidationError) as error:
        await call(hass, main, "set_segment_color", domain=DOMAIN, segments=[9, 13], color=list(_RED))
    assert error.value.translation_placeholders == {"reason": "Turn the base on to change its segments."}
    assert not lamp.written
    await call(hass, main, "set_segment_color", domain=DOMAIN, segments=[1, 9], color=list(_RED))
    assert lamp.written


def test_what_the_same_action_switches_on_takes_its_segments() -> None:
    model = resolve_for(MODELS["H607C"])
    base = intents.SegmentColour((((9,), _RED),))
    every = intents.SegmentColour(((tuple(range(1, 14)), _RED),))
    off = {("part", 0): False, ("part", 1): False}.get
    for paint in (base, every):
        with pytest.raises(BlockedError):
            allow(model, [paint], off)
        allow(model, [intents.Power(True), paint], off)
    allow(model, [intents.PartPower("base", True), base], off)


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_a_saved_effect_plays_whole_with_a_part_off(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.parts = True, [True, False]
    await setup_entry("H607C")
    main = er.async_get(hass).async_get_entity_id("light", DOMAIN, _ADDR)
    assert main
    content = {"kind": "static_rgb", "rgb_scale": 100, "segments": [list(_RED)] * 13}
    item = await saved(await hass_ws_client(hass), "All red", content)
    lamp.written.clear()
    await apply_custom_effect(hass, main, effect_id=item["id"])
    assert bytes.fromhex("33051501ff00000000000000ff1f00") in [bytes(sent)[:15] for sent in lamp.written]


@pytest.mark.parametrize("setting", ["speaker_pairing", "shield_mode"])
def test_speaker_settings_are_refused_while_the_speaker_is_off(setting) -> None:
    model = resolve_for(MODELS["H6020"])
    with pytest.raises(BlockedError, match=r"Turn on the Bluetooth speaker first\."):
        allow(model, [intents.SetRegister(setting, 1)], {"bluetooth_speaker": 0}.get)
    allow(model, [intents.SetRegister(setting, 1)], {"bluetooth_speaker": 1}.get)
    allow(model, [intents.SetRegister("bluetooth_speaker", 1)], {"bluetooth_speaker": 0}.get)


def test_the_editor_holds_sensitivity_while_sound_effects_is_on() -> None:
    settings = catalogue(resolve_for(MODELS["H8604"]))["video"]["settings"]
    held = {item["id"]: (item["off_while"], item["off_reason"]) for item in settings if "off_while" in item}
    assert held == {"video_sensitivity": ("sound_effects", "Turn off Sound Effects to change Sensitivity.")}


@pytest.mark.parametrize("lamp", ["H8604"], indirect=True)
async def test_a_look_with_sound_effects_and_sensitivity_is_sent_whole(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.mode = True, bytes([0, 0, 8, 50, 1, 2, 50])  # video, with sound effects on
    entry = await setup_entry("H8604")
    change = intents.VideoIntent(
        "movie", sound_effects=True, settings=(intents.VideoRegister("video_sensitivity", 25),)
    )
    lamp.written.clear()
    await entry.runtime_data.submit(change)
    sent = [bytes(item).hex()[:6] for item in lamp.written]
    assert sent.index("330500") < sent.index("33a901")
