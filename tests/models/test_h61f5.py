"""H61F5 installed strip length and Studio music sensitivity edits."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.effects.compiler import EffectError, compile_content
from custom_components.ha_govee_led_ble.effects.content import PAINTED_KIND
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from tests.conftest import call
from tests.e2e.test_studio import compact_live_status
from tests.fake_lamp import Domain, frame, lamp_for
from tests.identified import resolve_for
from tests.studio_client import live

MODEL = resolve_for(MODELS["H61F5"])
ENTITY = f"light.govee_{MODEL.sku.lower()}"
INSTALLED = {  # AA 40 replies as the lamp sends them: lights, segments, piano keys, day-and-night pieces
    "aa 40 00 15 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 ff": (21, 5, 16, 10),
    "aa 40 00 32 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 d8": (50, 10, 15, 7),
    "aa 40 00 33 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 d9": (51, 11, 16, 8),
    "aa 40 00 64 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8e": (100, 20, 30, 14),
}
BEYOND_TEN_METRES = "aa 40 00 65 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8f"


def _reporting(reply: str):
    literal = bytes.fromhex(reply)
    lights = int.from_bytes(literal[2:4])
    assert frame(QUERY_PREFIX, Domain.physical_ic_count, lights.to_bytes(2)) == literal
    return replace(lamp_for(MODEL.sku), lights=lights, section_count=None)


def _painted(lights: int) -> dict[str, object]:
    return {
        "kind": PAINTED_KIND,
        "background": [0, 0, 0],
        "effect": "clockwise",
        "speed": 50,
        "brightness": 80,
        "segments": [None] * lights,
    }


@pytest.mark.parametrize(
    ("lamp", "installed"), [(_reporting(reply), installed) for reply, installed in INSTALLED.items()], indirect=["lamp"]
)
async def test_installed_length_sets_segments_music_and_paint(hass, setup_entry, lamp, installed) -> None:
    lights, segments, piano_keys, day_and_night = installed
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    resolved = entry.runtime_data.resolved
    assert (resolved.lights, resolved.segments) == (lights, segments)

    await call(hass, ENTITY, "set_segment_color", domain=DOMAIN, segments=[segments], color=[1, 2, 3])
    assert len(lamp.segments) == segments
    assert lamp.segments[-1][1] == (1, 2, 3)

    assert resolved.music is not None
    presets = {mode.slug: mode.preset.settings for mode in resolved.music.modes if mode.preset is not None}
    assert presets["piano_keys"]["key_count"] == piano_keys
    assert presets["day_and_night"]["piece_count"] == day_and_night

    compile_content(resolved, _painted(lights), 1)
    with pytest.raises(EffectError, match=f"need {lights} lights"):
        compile_content(resolved, _painted(lights + 1), 1)


@pytest.mark.parametrize("lamp", [_reporting(BEYOND_TEN_METRES)], indirect=True)
async def test_installed_length_can_exceed_the_calibration_menu(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(MODEL.sku)
    assert entry.state is ConfigEntryState.LOADED, entry.reason
    assert entry.runtime_data.device.identity.physical_ic_count == 101
    direct = resolve_for(MODEL.product, lights=int.from_bytes(bytes.fromhex(BEYOND_TEN_METRES)[2:4]))
    assert (direct.lights, direct.segments) == (101, 21)


@pytest.mark.parametrize(
    ("slug", "code"),
    [
        ("bloom", 0x30),
        ("shiny", 0x31),
        ("separation", 0x32),
        ("hopping", 0x33),
        ("piano_keys", 0x34),
        ("fountain", 0x35),
        ("day_and_night", 0x37),
    ],
)
@pytest.mark.parametrize("lamp", [MODEL.sku], indirect=True)
async def test_studio_sensitivity_edit_sends_only_the_selector(
    hass, setup_entry, lamp, hass_ws_client, slug, code
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    content = music_template(entry.runtime_data.resolved, slug)
    mark = len(lamp.written)
    assert (await live(client, entry, 1, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    assert any(frame[0] == 0xA3 for frame in lamp.written[mark:])

    content["sensitivity"] = 60
    mark = len(lamp.written)
    assert (await live(client, entry, 2, content))["success"]
    assert (await compact_live_status(hass))["phase"] == "confirmed"
    writes = [frame for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert [write[:5] for write in writes] == [bytes((0x33, 0x05, 0x13, code, 60))]
