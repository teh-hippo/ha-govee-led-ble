"""A clean planned release keeps the whole-strip RGB proof; any other release revokes it."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from bleak.exc import BleakError

from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode
from tests.coordinator_test_support import _CONFIGURATION_URL


def _coordinator(hass, disconnect):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H7025", configuration_url=_CONFIGURATION_URL)
    coord.pact_type, coord.pact_code = 1, 1
    coord._resolve_device_profile()
    client = MagicMock(is_connected=True, disconnect=AsyncMock(side_effect=disconnect), start_notify=AsyncMock())
    coord._client = client
    coord._notification_token = object()
    coord.color_mode = ParsedMode.COLOUR
    coord.segment_colors = [(255, 0, 128)] * coord.profile.segment_count
    coord.segment_state_source = "observed"
    coord._static_rgb_known = True
    return coord, client


async def test_clean_planned_release_keeps_static_rgb_proof(hass):
    coord, client = _coordinator(hass, lambda: setattr(client, "is_connected", False))
    await coord._disconnect_locked(planned_release=True)
    assert coord._client is None
    assert coord._static_rgb_known
    assert coord.capture_effect_control_state().static_rgb_known


@pytest.mark.parametrize("release", ["unplanned", "failed"])
async def test_other_releases_revoke_static_rgb_proof(hass, release):
    def disconnect():
        if release == "failed":
            raise BleakError("Disconnect failed")
        client.is_connected = False

    coord, client = _coordinator(hass, disconnect)
    await coord._disconnect_locked(planned_release=release == "failed")
    assert not coord._static_rgb_known


async def test_segment_readback_mismatch_still_revokes_kept_proof(hass):
    coord, client = _coordinator(hass, lambda: setattr(client, "is_connected", False))
    await coord._disconnect_locked(planned_release=True)
    assert coord._static_rgb_known
    coord._apply_segment_palette([(255, 255, 255)] * coord.profile.segment_count, None)
    assert not coord._static_rgb_known


async def test_clean_planned_release_keeps_segment_kelvin_intent_for_ambiguous_profiles(hass):
    from custom_components.ha_govee_led_ble.coordinator_recovery import static_segment_kelvin
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import table_kelvin_rgb

    coord, client = _coordinator(hass, lambda: setattr(client, "is_connected", False))
    coord._static_rgb_known = False
    coord.color_temp_kelvin = 2700
    coord.color_temp_kelvin_source = "retained"
    coord.segment_colors = [table_kelvin_rgb(2700)] * coord.profile.segment_count
    coord.segment_kelvin = [2700] * coord.profile.segment_count

    await coord._disconnect_locked(planned_release=True)
    assert coord.segment_kelvin == [2700] * coord.profile.segment_count
    coord._client = client
    client.is_connected = True
    coord._notify_started_monotonic = 0.0
    coord._field_received_at["segment_colors"] = coord._field_received_at["color_mode"] = 1.0
    coord._observed_mode_write_generation = coord._mode_write_generation
    coord._observed_mode_profile_generation = coord._profile_generation
    assert (
        static_segment_kelvin(coord.capture_effect_control_state(), coord.profile)
        == (2700,) * coord.profile.segment_count
    )

    coord._apply_segment_palette([(255, 0, 0)] * coord.profile.segment_count, None)
    assert coord.segment_kelvin == [None] * coord.profile.segment_count


@pytest.mark.parametrize("release", ["unplanned", "failed"])
async def test_other_releases_revoke_segment_kelvin_intent(hass, release):
    def disconnect():
        if release == "failed":
            raise BleakError("Disconnect failed")
        client.is_connected = False

    coord, client = _coordinator(hass, disconnect)
    coord._static_rgb_known = False
    coord.segment_kelvin = [2700] * coord.profile.segment_count

    await coord._disconnect_locked(planned_release=release == "failed")
    assert coord.segment_kelvin == [None] * coord.profile.segment_count


async def test_full_coverage_segment_paint_establishes_static_rgb_proof_across_planned_release(hass):
    from custom_components.ha_govee_led_ble.light_commands import build_segment_color

    coord, client = _coordinator(hass, lambda: setattr(client, "is_connected", False))
    client.write_gatt_char = AsyncMock()
    coord._static_rgb_known = False
    coord.segment_kelvin = [None] * coord.profile.segment_count
    count = coord.profile.segment_count

    first = build_segment_color(range(1, 6), 255, 0, 0, "H7025", profile=coord.profile)
    second = build_segment_color(range(6, count + 1), 0, 255, 0, "H7025", profile=coord.profile)
    await coord._async_write_packet(client, first, arm_expected=True)
    assert not coord._static_rgb_known
    await coord._async_write_packet(client, second, arm_expected=True)
    # Readable-segment profiles promote the RGB proof only after matching AA A5 readback.
    assert not coord._static_rgb_known
    expected = [(255, 0, 0)] * 5 + [(0, 255, 0)] * (count - 5)
    coord._apply_segment_palette(expected, None)
    assert coord._static_rgb_known
    assert coord.segment_kelvin == [0] * count

    await coord._disconnect_locked(planned_release=True)
    assert coord._static_rgb_known
    assert coord.segment_kelvin == [0] * count

    # Unconfirmed write cleanup revokes the strip-wide RGB proof.
    coord.segment_state_source = "optimistic"
    coord._discard_unconfirmed_source_colours([second])
    assert not coord._static_rgb_known


async def test_planned_release_revokes_write_only_segment_kelvin_and_fresh_kelvin_clears_stale_rgb(hass):
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedColorModeResponse

    write_only = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:01", "H6117", configuration_url=_CONFIGURATION_URL)
    client = MagicMock(
        is_connected=True, disconnect=AsyncMock(side_effect=lambda: setattr(client, "is_connected", False))
    )
    write_only._client = client
    write_only._notification_token = object()
    write_only.segment_kelvin = [0] * write_only.profile.segment_count
    await write_only._disconnect_locked(planned_release=True)
    assert write_only.segment_kelvin == [None] * write_only.profile.segment_count

    coord, client2 = _coordinator(hass, lambda: setattr(client2, "is_connected", False))
    coord.segment_kelvin = [0] * coord.profile.segment_count
    coord._apply_color_mode_payload(ParsedColorModeResponse(ParsedMode.COLOUR, color_temp_kelvin=2700))
    assert not coord._static_rgb_known
    assert coord.segment_kelvin == [None] * coord.profile.segment_count

    # Matching Kelvin intents survive a positive whole-strip Kelvin readback.
    coord.segment_kelvin = [4200] * coord.profile.segment_count
    coord._apply_color_mode_payload(ParsedColorModeResponse(ParsedMode.COLOUR, color_temp_kelvin=4200))
    assert coord.segment_kelvin == [4200] * coord.profile.segment_count


async def test_mismatching_readback_before_planned_release_cannot_promote_rgb_proof(hass):
    from custom_components.ha_govee_led_ble.light_commands import build_segment_color

    coord, client = _coordinator(hass, lambda: setattr(client, "is_connected", False))
    client.write_gatt_char = AsyncMock()
    count = coord.profile.segment_count
    coord._static_rgb_known = False
    coord.segment_kelvin = [0] * count
    coord.segment_colors = [(10, 20, 30)] * count

    await coord._async_write_packet(
        client, build_segment_color([1], 255, 0, 0, "H7025", profile=coord.profile), arm_expected=True
    )
    # In-window mismatching readback replaces segment_colors while leaving segment_colour_0 pending.
    mismatched = [(255, 174, 84)] + [(10, 20, 30)] * (count - 1)
    coord._apply_segment_palette(mismatched, None)
    assert not coord._static_rgb_known

    await coord._disconnect_locked(planned_release=True)
    assert coord.segment_kelvin[0] is None
    assert not coord._static_rgb_known
    # Replaying the same mismatching palette after reconnect must not promote RGB proof.
    coord._apply_segment_palette(mismatched, None)
    assert not coord._static_rgb_known
