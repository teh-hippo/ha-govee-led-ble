"""Ordinary editor Apply through the registered model, including confirmed activation."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.h6022 import MODEL
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import PaletteDiy, frames
from tests.studio_client import saved, ws

LAMP_SKU = "H6022"


@pytest.mark.parametrize(
    ("family", "palette", "body"),
    [(5, [[255, 0, 0]], "04 05 00 32 03 ff0000"), (0, [[255, 0, 0], [0, 0, 255]], "04 00 00 32 06 ff0000 0000ff")],
)
async def test_apply_to_selected_destination(hass, setup_entry, lamp, hass_ws_client, family, palette, body) -> None:
    entry = await setup_entry(LAMP_SKU)
    client = await hass_ws_client(hass)
    content = {"kind": "palette", "family": family, "variant": 0, "speed": 50, "palette": palette}
    item = await saved(client, "Test palette", content)
    mark = len(lamp.written)
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=item["version"],
        updated_at=item["updated_at"],
        diy_destination_consent={
            "config_entry_id": entry.entry_id,
            "minimum": 1,
            "maximum": 240,
            "destination": 37,
            "overwrite_confirmed": True,
        },
    )
    assert result["success"], result
    deployment = result["result"]["deployment"]
    assert (deployment["phase"], deployment["diy_code"]) == ("confirmed", 37)
    sent = lamp.written[mark:]
    ((end, envelope),) = uploads(sent)
    assert envelope[2:] == bytes.fromhex(body).ljust(len(envelope) - 2, b"\0")
    assert sent[end + 1].startswith(bytes.fromhex("33 05 0a 25 00"))
    assert lamp.mode == bytes.fromhex("0a 25 00")


@pytest.mark.parametrize(
    ("family", "variant", "speed", "body"),
    [
        (15, 0, 1, "0f 00 01"),
        (9, 0, 0, "09 00 00"),
        (14, 13, 0, "0e 0d 00"),
        (14, 14, 0, "0e 0e 00"),
        (82, 13, 0, "52 0d 00"),
        (82, 14, 0, "52 0e 00"),
        (82, 57, 0, "52 39 00"),
        (82, 58, 0, "52 3a 00"),
        (83, 0, 1, "53 00 01"),
    ],
)
def test_basic_palette(family, variant, speed, body) -> None:
    palette = [[1, 2, 3]] if family != 9 else [[1, 2, 3], [4, 5, 6]]
    content = {"kind": "palette", "family": family, "variant": variant, "speed": speed, "palette": palette}
    intent = compile_content(MODEL, content, diy_code=37).intent
    ((_, envelope),) = uploads(frames(MODEL, intent))
    colours = "06 010203 040506" if family == 9 else "03 010203"
    assert envelope[2:].startswith(bytes.fromhex(f"04 {body} {colours}"))
    if speed:
        with pytest.raises(EffectError):
            compile_content(MODEL, {**content, "speed": 0}, diy_code=37)
    if family == 9:
        with pytest.raises(EffectError):
            compile_content(MODEL, {**content, "palette": palette[:1]}, diy_code=37)


def test_gradual_refusals() -> None:
    content = {"kind": "palette", "family": 0, "variant": 0, "speed": 50, "palette": [[255, 0, 0]]}
    with pytest.raises(EffectError, match="2 to 8"):
        compile_content(MODEL, content, diy_code=37)
    with pytest.raises(EffectError, match="DIY destination from 1 to 240"):
        compile_content(MODEL, {**content, "palette": [[255, 0, 0], [0, 0, 255]]}, diy_code=0)
    valid = {**content, "palette": [[255, 0, 0], [0, 0, 255]]}
    for field in ("family", "variant"):
        with pytest.raises(EffectError, match="not in the catalogue"):
            compile_content(MODEL, {**valid, field: False}, diy_code=37)
    intent = compile_content(MODEL, valid, diy_code=37).intent
    assert isinstance(intent, PaletteDiy)
    with pytest.raises(ValueError, match="variants"):
        frames(MODEL, replace(intent, pairs=((0, 1),)))
