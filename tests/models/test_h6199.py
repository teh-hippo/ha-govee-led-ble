"""H6199 catalogue and video routes."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.h6199 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Read, VideoSetting, resolve
from custom_components.ha_govee_led_ble.protocol.transport import xor_checksum
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode


@pytest.mark.parametrize("protocol", [2, 3, 4])
def test_music_defaults_to_maximum_sensitivity(protocol) -> None:
    model = resolve(MODEL, "1.10.04", "3.02.01", (protocol, 1))
    (selector,) = intents.frames(model, intents.MusicIntent("rhythm", power_on=False))
    assert selector[2:5] == bytes.fromhex("13 03 63")
    (quiet,) = intents.frames(model, intents.MusicIntent("rhythm", sensitivity=0, power_on=False))
    assert quiet[2:5] == bytes.fromhex("13 03 00")
    with pytest.raises(EffectError, match="sensitivity"):
        compile_content(model, {"kind": "music", "mode": "rhythm", "sensitivity": 100})


@pytest.mark.parametrize("protocol", [1, 2, 3, 4])
def test_manual_white_balance(protocol) -> None:
    model = resolve(MODEL, "1.08.11", "3.02.01", (protocol, 1), wifi_firmware="1.00.23", wifi_hardware="1.03.00")
    assert Read.WHITE_BALANCE in model.reads
    assert intents.frames(model, intents.Query(Read.WHITE_BALANCE))[0][:3] == bytes.fromhex("aa a9 00")
    payload = bytes.fromhex("aa a9 00 06 00 00 00 01 07 0a").ljust(19, b"\0")
    reply = decode(model, payload + bytes([xor_checksum(payload)]))
    assert isinstance(reply, Reply) and reply.fields["white_balance"] == 1
    content = {"kind": "video", "mode": "movie", "white_balance_position": 1}
    if protocol == 1:
        assert VideoSetting.WHITE_BALANCE not in model.video_settings
        assert "white_balance" not in intents.settings(model, reply.fields.get)
        with pytest.raises(EffectError, match="manual white balance"):
            compile_content(model, content)
        with pytest.raises(ValueError, match="does not support video"):
            intents.frames(model, intents.WhiteBalance(1))
    else:
        intent = compile_content(model, content).intent
        assert isinstance(intent, intents.VideoIntent)
        assert intents.frames(model, intent.settings[0])[0][:7] == bytes.fromhex("33 a9 00 03 01 07 0a")


def test_early_catalogue_uses_scene_codes() -> None:
    model = resolve(MODEL, "1.06.01", "1.00.00", (1, 1))
    for name, code in (
        ("sweet", 107),
        ("dracarys", 16182),
        ("awaken c", 13894),
        ("green reign", 16183),
        ("halloween-a", 110),
    ):
        *upload, start = intents.frames(model, intents.Scene(name))
        assert upload and start[2:5] == b"\x04" + code.to_bytes(2, "little")


@pytest.mark.parametrize(
    ("protocol", "firmware", "wifi", "board", "route", "zones"),
    [
        (1, "1.07.00", "1.00.28", "1.00.01", None, False),
        (1, "1.07.01", "1.00.28", "1.00.01", "mode", False),
        (2, "1.07.01", "1.00.28", "1.00.01", None, False),
        (2, "1.09.11", "1.00.28", "1.00.99", "register", False),
        (2, "1.09.11", "1.00.28", "1.01.00", None, False),
        (3, "1.09.11", "1.00.28", "1.03.00", None, False),
        (4, "1.09.11", "1.00.29", "1.03.00", "register", False),
        (1, "1.09.11", "1.00.29", "1.03.00", "mode", False),
        (1, "1.10.02", "1.00.30", "1.03.00", "mode", True),
        (2, "1.10.02", "1.00.30", "1.03.00", None, True),
        (1, "1.10.02", "1.00.30", None, None, False),
    ],
)
def test_video_level(protocol, firmware, wifi, board, route, zones) -> None:
    model = resolve(MODEL, firmware, "3.02.01", (protocol, 1), wifi_firmware=wifi, wifi_hardware=board)
    assert (VideoSetting.RELATIVE_BRIGHTNESS in model.video_settings) is zones
    assert (VideoSetting.WHOLE_RELATIVE_BRIGHTNESS in model.video_settings) is (route is not None)
    content = {"kind": "video", "mode": "movie", "whole_relative_brightness": 37}
    if route is None:
        with pytest.raises(EffectError):
            compile_content(model, content)
        return
    intent = compile_content(model, content).intent
    assert isinstance(intent, intents.VideoIntent)
    if route == "mode":
        assert not intent.settings
        sent = intents.frames(model, intent)[0]
        assert sent[8] == 37
        assert intents.setting_fields(model, intent)["video_brightness"] == 37
        payload = b"\xaa" + sent[1:19]
        reply = decode(model, payload + bytes([xor_checksum(payload)]))
        assert isinstance(reply, Reply) and reply.fields["video_brightness"] == 37
    else:
        assert Read.WHOLE_RELATIVE_BRIGHTNESS in model.reads
        assert intents.frames(model, intent.settings[0])[0][:5] == bytes.fromhex("33 a9 02 01 25")
        assert intents.frames(model, intents.Query(Read.WHOLE_RELATIVE_BRIGHTNESS))[0][:3] == bytes.fromhex("aa a9 02")
        payload = bytes.fromhex("aa a9 02 01 25").ljust(19, b"\0")
        reply = decode(model, payload + bytes([xor_checksum(payload)]))
        assert isinstance(reply, Reply) and reply.fields["whole_relative_brightness"] == 37
