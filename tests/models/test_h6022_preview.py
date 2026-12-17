"""H6022 whole-lamp temperature survives a catalogue scene preview."""

from custom_components.ha_govee_led_ble.studio import DATA_KEY
from tests.conftest import call
from tests.fake_lamp import frame
from tests.studio_client import SESSION, cancel, ws

LAMP_SKU = "H6022"
ENTITY = "light.govee_h6022"


async def test_cancel_restores_temperature_after_scene_preview(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power, lamp.brightness = True, 60
    entry = await setup_entry(LAMP_SKU)
    state = await call(hass, ENTITY, color_temp_kelvin=4000)
    assert state.attributes["color_temp_kelvin"] == lamp.kelvin == 4000

    # A change at the lamp: Cancel must use its last report, not the last service argument.
    lamp.kelvin = 3500
    lamp.segments[0] = (100, (255, 201, 135))
    lamp.clients[-1].notify(frame(0xAA, 0x05, 0x0D, 0, 0, 0, 0x0D, 0xAC, 255, 201, 135))
    assert hass.states.get(ENTITY).attributes["color_temp_kelvin"] == 3500

    client = await hass_ws_client(hass)
    preview = await ws(
        client,
        "preview/apply",
        session_id=SESSION,
        sequence=1,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        scene_id=11278,
        effect_id=18598,
    )
    assert preview["success"], preview
    await hass.async_block_till_done(wait_background_tasks=True)
    assert lamp.mode == bytes.fromhex("04 2c 00")  # Forest

    mark = len(lamp.written)
    (outcome,) = await cancel(client)
    await hass.async_block_till_done()
    assert outcome["outcome"] == "restored", outcome
    assert any(data.startswith(bytes.fromhex("33 05 0d 000000 0dac ffc987")) for data in lamp.written[mark:])
    assert (lamp.mode, lamp.kelvin, lamp.power, lamp.brightness) == (None, 3500, True, 60)
    state = hass.states.get(ENTITY)
    assert state.attributes["color_mode"] == "color_temp"
    assert state.attributes["color_temp_kelvin"] == 3500


async def test_preview_without_cancel_when_reported_temperature_cannot_be_restored(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power, lamp.brightness = True, 60
    entry = await setup_entry(LAMP_SKU)
    await call(hass, ENTITY, color_temp_kelvin=4000)
    lamp.kelvin = 2400
    lamp.clients[-1].notify(frame(0xAA, 0x05, 0x0D, 0, 0, 0, 0x09, 0x60, 255, 162, 60))
    mark = len(lamp.written)
    client = await hass_ws_client(hass)
    preview = await ws(
        client,
        "preview/apply",
        session_id=SESSION,
        sequence=1,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        scene_id=11278,
        effect_id=18598,
    )
    assert preview["success"], preview
    await hass.async_block_till_done(wait_background_tasks=True)
    session = hass.data[DATA_KEY].live.sessions[SESSION]
    assert session.status["phase"] == "confirmed"
    assert not session.status["can_cancel"]
    assert [packet for packet in lamp.written[mark:] if packet[0] in (0x33, 0xA3)]
    assert (await cancel(client))[0]["outcome"] == "not_restorable"
