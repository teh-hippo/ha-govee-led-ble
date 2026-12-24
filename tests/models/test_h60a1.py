import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND, EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import Query, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.studio import projection
from tests.fake_lamp import frame

MODEL = MODELS["H60A1"].resolve()


@pytest.mark.parametrize("protocol", [None, "1/1", "2/1", "2/2"])
def test_startup_reads_panel_brightness(protocol: str | None) -> None:
    model = MODELS["H60A1"].resolve(protocol=protocol, firmware="1.02.20", hardware="1.02.00")
    assert Read.BRIGHTNESS in [step.read for step in model.status.connect]
    [query] = frames(model, Query(Read.BRIGHTNESS))
    assert query == frame(0xAA, 4)
    assert decode(model, frame(0xAA, 4, 50, 90)) == Reply((Read.BRIGHTNESS, 0), {"brightness": 50})


def test_basic_fade_whole_light_accepts_zero_speed_and_encodes_red() -> None:
    content = {
        "kind": PALETTE_KIND,
        "family": 0,
        "variant": 0,
        "speed": 0,
        "palette": [[255, 0, 0]],
    }

    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    assert sent[-1].startswith(bytes.fromhex("33 05 0a 25 00"))

    assert envelope[3:10] == bytes.fromhex("00000003ff0000")


def test_h60a1_palette_whole_label_music_and_chase_limit() -> None:
    projected = projection.catalogue(MODEL)["palette"]["effects"]
    assert all(effect["id"] != "music" for effect in projected)
    assert [effect["variations"][0]["label"] for effect in projected[:3]] == ["Whole light"] * 3
    with pytest.raises(EffectError, match="4/8 is not in the catalogue"):
        compile_content(
            MODEL,
            {"kind": PALETTE_KIND, "family": 4, "variant": 8, "speed": 50, "palette": [[255, 0, 0]]},
            diy_code=37,
        )
    compiled = compile_content(
        MODEL,
        {"kind": PALETTE_KIND, "family": 10, "variant": 0, "speed": 50, "palette": [[255, 0, 0]] * 8},
        diy_code=37,
    )
    assert compiled.signature == "diy:37"
    with pytest.raises(EffectError, match="to 8 colours"):
        compile_content(
            MODEL,
            {"kind": PALETTE_KIND, "family": 10, "variant": 0, "speed": 50, "palette": [[255, 0, 0]] * 9},
            diy_code=37,
        )
