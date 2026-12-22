"""Each lamp's file owns how its replies are read, and no reply is refused over a value the app would read."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import resolve
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame

MODELS_DIR = Path(registry.__file__).parent
# Values without a meaning of their own, and blocks only one lamp reads.
SHARED = {"shared_values", "projector", "scene_groups", "source_parts", "part_info", "retained_music", "indexed_parts"}
# What tells one message from another may refuse a frame; a value may not.
TELLS_MESSAGES_APART = {
    *("header", "domain", "report", "opcode", "selector", "setting", "mode", "group", "command", "discriminator"),
    *("prefix", "marker", "records"),
}


def _types(field: dict[str, Any]) -> Iterator[str]:
    kind = field.get("type")
    yield from [kind] if isinstance(kind, str) else map(str, kind["cases"].values()) if isinstance(kind, dict) else []


def _reply_problems(schema: dict[str, Any]) -> list[str]:
    types, seen, problems = schema["types"], set(), []
    waiting = [name for name in ("notify", "bulk_payload") if name in types]
    while waiting:
        if (name := waiting.pop()) in seen:
            continue
        seen.add(name)
        node = types[name]
        fields = [*node.get("seq", ()), *({"id": key, **value} for key, value in node.get("instances", {}).items())]
        for field in fields:
            if field["id"] not in TELLS_MESSAGES_APART and field.keys() & {"valid", "contents"}:
                problems.append(f"{name}.{field['id']} refuses a value")
            for used in _types(field):
                head = used.split("(")[0].strip()
                if head in types:
                    waiting.append(head)
                elif ("::" in head and head.split("::")[0] not in SHARED) or (
                    "::" not in head and not re.fullmatch(r"[usb]\d\w*|strz?", head)
                ):
                    problems.append(f"{name}.{field['id']} is read by the shared {head}")
    return problems


@pytest.mark.parametrize("sku", MODELS)
def test_a_lamp_owns_its_replies(sku: str) -> None:
    folder = MODELS[sku].folder
    assert _reply_problems(yaml.safe_load((MODELS_DIR / folder / f"{folder}.ksy").read_text(encoding="utf-8"))) == []


@pytest.mark.parametrize("sku", MODELS)
@pytest.mark.parametrize("filler", [0x00, 0x01, 0x7F, 0xFF])
def test_no_mode_reply_breaks_the_decoder(sku: str, filler: int) -> None:
    pair = max(MODELS[sku].protocol_ids)
    model = resolve(MODELS[sku], "9.99.99", "9.99.99", pair, wifi_firmware="9.99.99", wifi_hardware="9.99.99")
    for mode in range(256):
        decode(model, frame(0xAA, 0x05, mode, *[filler] * 16))


@pytest.mark.parametrize(
    ("sku", "reply", "fields"),
    [
        ("H8604", "aa 07 08 00 00 02 65 02 0b", {"hdmi_box_light": (False, 101, False, 11)}),
        ("H8604", "aa 07 08 00 00 01 00 00 00", {"hdmi_box_light": (True, 0, True, 0)}),
        ("H8604", "aa a9 0e 01 ff", {"video_saturation": 255}),
        ("H8604", "aa a9 01 01 65", {"video_sensitivity": 101}),
        ("H8604", "aa a9 05 04 0a 65 1e ff", {"colour_calibration": (10, 101, 30, 255)}),
        ("H8604", "aa a9 0c 03 02 2c 01", None),
        ("H6199", "aa ae 01 04 0a 65 1e ff", {"relative_brightness": (10, 101, 30, 255)}),
        ("H617A", "aa 06 31 2e 30 36 2e 30 30 00 41 42", {}),
    ],
)
def test_a_reported_value_beyond_the_command_limits_is_read(sku: str, reply: str, fields: Any) -> None:
    pair = max(MODELS[sku].protocol_ids)
    model = resolve(MODELS[sku], "9.99.99", "3.02.01", pair, wifi_firmware="9.99.99", wifi_hardware="1.03.00")
    if sku == "H8604":
        model = resolve(MODELS[sku], "9.99.99", "9.99.99", pair, wifi_firmware="2.02.11", wifi_hardware="2.01.11")
    event = decode(model, frame(*bytes.fromhex(reply)))
    assert isinstance(event, Reply)
    if fields is not None:
        assert dict(event.fields) == fields
    if sku == "H617A":
        assert event.identity == {"firmware": "1.06.00"}


def test_bytes_after_the_last_segment_are_ignored() -> None:
    model = resolve(MODELS["H617A"], "3.02.24", "3.01.01", (10, 1))
    size = model.status.page_size
    last = -(-model.segments // size)
    event = decode(model, frame(0xAA, 0xA5, last, *range(1, 17)))
    assert isinstance(event, Reply) and event.fields
    assert max(key[1] for key in event.fields if isinstance(key, tuple)) == model.segments


@pytest.mark.parametrize(
    ("mode", "calm", "colour", "sent"),
    [
        ("rhythm", True, (0x11, 0x22, 0x33), "33 05 13 03 32 01 00 01 11 22 33"),
        ("rhythm", False, None, "33 05 13 03 32 00 00 00 00 00 00"),
        ("rolling", None, (0x11, 0x22, 0x33), "33 05 13 06 32 00 00 01 11 22 33"),
        ("energetic", None, None, "33 05 13 05 32"),
    ],
)
def test_h8604_music_keeps_a_zero_before_the_fixed_colour(mode: str, calm: bool | None, colour: Any, sent: str) -> None:
    model = resolve(MODELS["H8604"], "1.01.02", "3.04.13", (2, 1), wifi_firmware="2.02.11", wifi_hardware="2.01.11")
    (frame_sent,) = intents.frames(
        model, intents.MusicIntent(mode, sensitivity=50, calm=calm, colour=colour, power_on=False)
    )
    assert frame_sent == frame(*bytes.fromhex(sent))


@pytest.mark.parametrize(
    ("sku", "protocol", "low", "high"),
    [("H70B1", 1, 2000, 9000), ("H7046", 1, 2700, 6500), ("H7046", 2, 2700, 6500), ("H7046", 3, 1000, 10000)],
)
def test_colour_temperature_range(sku: str, protocol: int, low: int, high: int) -> None:
    kelvin = resolve(MODELS[sku], "1.01.26", "1.00.00", (1, protocol)).commands.kelvin
    assert (kelvin.low, kelvin.high) == (low, high)


def test_h607c_brightness_report_is_its_second_byte() -> None:
    model = resolve(MODELS["H607C"], "3.02.01", "3.04.01", (2, 1))
    event = decode(model, frame(0xEE, 0x20, 0x02, 0x3C))
    assert isinstance(event, Reply) and event.fields == {"brightness": 60}


def test_h60b0_switch_report_without_a_known_protocol_reports_power() -> None:
    event = decode(MODELS["H60B0"], frame(0xEE, 0x30, 0x01, 0xE1))
    assert isinstance(event, Reply) and set(event.fields) == {"power"}


@pytest.mark.parametrize(("calm", "style"), [(True, 0), (False, 1)])
def test_original_h6199_rhythm_style(calm: bool, style: int) -> None:
    model = resolve(MODELS["H6199"], "1.07.02", "1.00.01", (1, 1))
    (sent,) = intents.frames(model, intents.MusicIntent("rhythm", sensitivity=50, calm=calm, power_on=False))
    assert sent[:6] == bytes([0x33, 0x05, 0x0C, 0x05, 50, style])
