import asyncio
import base64
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from typing import cast
from unittest.mock import ANY, AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import voluptuous as vol
from bleak import BleakError
from homeassistant.components.light import ColorMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.restore_state import RestoredExtraData

from custom_components.ha_govee_led_ble.const import (
    MODEL_PROFILES,
    ModelProfile,
    ReadDomain,
    default_effect_categories,
    default_effect_families,
    device_profile,
)
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_refresh import RefreshRequest
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode
from custom_components.ha_govee_led_ble.effect_active_workspace import (
    ActiveEffectWorkspace,
    ActiveEffectWorkspaceRepository,
)
from custom_components.ha_govee_led_ble.effect_application import effect_compatibility_payload
from custom_components.ha_govee_led_ble.effect_backend import EffectBackend
from custom_components.ha_govee_led_ble.effect_catalogue import MODEL_EFFECT_CATALOGUES
from custom_components.ha_govee_led_ble.effect_compiler import CompiledMusicProfile, CompiledVideoProfile
from custom_components.ha_govee_led_ble.effect_deployments import (
    DeploymentPhase,
    DeploymentRecord,
    EffectDeploymentRepository,
    ObservationConfidence,
    PriorControlState,
)
from custom_components.ha_govee_led_ble.effect_domain import (
    BuiltinScene,
    CatalogueRef,
    EffectValidationError,
    LayeredEffect,
    LibraryItem,
    MusicProfile,
    Origin,
    PaletteDiyEffect,
    RelativeBrightness,
    SingleEffect,
    SourceKind,
    StaticRgbComposition,
    TypedSingleDiyEffect,
    VideoProfile,
)
from custom_components.ha_govee_led_ble.effect_identity import EffectDeviceCache
from custom_components.ha_govee_led_ble.effect_runtime import EffectDeploymentEngine, async_apply_compiled_profile
from custom_components.ha_govee_led_ble.effect_scene_defaults import NativeSceneDefault
from custom_components.ha_govee_led_ble.effect_selector import (
    effect_selector_entries,
    resolve_effect_selector,
)
from custom_components.ha_govee_led_ble.effect_storage import LibrarySnapshot
from custom_components.ha_govee_led_ble.effect_template_defaults import CatalogueTemplateDefault
from custom_components.ha_govee_led_ble.effect_websocket import _device_payload
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_blank_screen_query,
    build_brightness,
    build_h617a_scene,
    build_power,
    build_video_mode,
    table_kelvin_rgb,
)
from custom_components.ha_govee_led_ble.govee_encryption import GoveeCryptoError, GoveeTransportError
from custom_components.ha_govee_led_ble.h6102_capabilities import resolve_h6102_capabilities
from custom_components.ha_govee_led_ble.light import (
    GoveeBLELight,
    _coerce_segment_brightness,
    _coerce_segment_colors,
    _coerce_static_color,
    async_setup_entry,
)
from custom_components.ha_govee_led_ble.light_commands import (
    build_color_rgb,
    build_color_temp,
)
from custom_components.ha_govee_led_ble.light_services import (
    _PAINT_SEGMENTS_SCHEMA,
    _SEGMENTS,
    async_register_light_services,
)
from custom_components.ha_govee_led_ble.music_commands import prepare_music_request
from custom_components.ha_govee_led_ble.music_semantics import music_variant
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENE_LABELS, MODEL_SCENES, SCENE_ENTRIES, SCENES
from custom_components.ha_govee_led_ble.transport import WRITE_UUID, xor_checksum
from tests.storage_test_double import InMemoryVersionedDocumentStore


@pytest.fixture(autouse=True)
def coordinator_scene_code(mock_coordinator):
    mock_coordinator.scene_code = None


@pytest.fixture
def light(mock_coordinator):
    e = GoveeBLELight(mock_coordinator)
    e.async_write_ha_state = MagicMock()
    return e


@pytest.fixture
def h6199_light(mock_h6199_coordinator):
    mock_h6199_coordinator.is_on = False
    mock_h6199_coordinator.effect = None
    e = GoveeBLELight(mock_h6199_coordinator)
    e.async_write_ha_state = MagicMock()
    return e


def _h6102_light(mock_coordinator, firmware=None, firmware_source=None, *, pact_type=None):
    resolution = resolve_h6102_capabilities(firmware, firmware_source, pact_type=pact_type, pact_code=1)
    mock_coordinator.model = "H6102"
    mock_coordinator.profile = resolution.profile
    mock_coordinator.effect_families = frozenset()
    mock_coordinator.effect_categories = frozenset()
    mock_coordinator.scene_name_set = frozenset()
    mock_coordinator.segment_colors = []
    mock_coordinator.segment_brightness = []
    light = GoveeBLELight(mock_coordinator)
    light.async_write_ha_state = MagicMock()
    return light


async def test_h6102_bootstrap_controls_follow_resolved_capabilities(mock_coordinator):
    light = _h6102_light(mock_coordinator)
    mock_coordinator.is_on = True

    assert light.supported_color_modes == {ColorMode.BRIGHTNESS}
    assert light.assumed_state is False

    await light.async_turn_on(brightness=128)

    assert [item.args[0] for item in mock_coordinator.send_command.await_args_list] == [
        build_brightness(50, "H6102"),
    ]
    mock_coordinator.refresh_state.assert_awaited()


async def test_h6102_extended_rgb_uses_the_pact_selected_shared_kaitai_path(mock_coordinator):
    light = _h6102_light(mock_coordinator, "1.03.01", "configured", pact_type=10)
    mock_coordinator.is_on = True

    await light.async_turn_on(rgb_color=(32, 64, 96))

    assert light.supported_color_modes == {ColorMode.RGB, ColorMode.COLOR_TEMP}
    assert [item.args[0] for item in mock_coordinator.send_command.await_args_list] == [
        build_color_rgb(
            32,
            64,
            96,
            "H6102",
            profile=mock_coordinator.profile,
        ),
    ]


async def test_h6102_zero_brightness_uses_power_off_only(mock_coordinator):
    light = _h6102_light(mock_coordinator)
    mock_coordinator.is_on = True
    mock_coordinator.brightness_pct = 50

    await light.async_turn_on(brightness=0, rgb_color=(1, 2, 3))

    mock_coordinator.send_command.assert_awaited_once_with(build_power(False, "H6102"))
    assert mock_coordinator.is_on is False
    assert mock_coordinator.brightness_pct == 50


def test_basic_and_color_props(light, mock_coordinator):
    assert light.unique_id == "aabbccddeeff" and light.is_on is False
    mock_coordinator.brightness_pct = 50
    assert light.brightness == 128
    labels = sorted(MODEL_SCENE_LABELS["H617A"].values(), key=str.casefold)
    assert light.effect_list[0] == "off"
    assert set(labels) - {"Energetic", "Rhythm", "Bloom"} <= set(light.effect_list)
    assert {"Energetic [Scene]", "Rhythm [Scene]", "Bloom [Scene]"} <= set(light.effect_list)
    mock_coordinator.effect = "rainbow"
    assert light.effect == "Rainbow"
    mock_coordinator.effect = None
    assert light.effect == "off"
    mock_coordinator.rgb_color = (128, 64, 32)
    mock_coordinator.color_temp_kelvin = 4000
    light._attr_color_mode = ColorMode.RGB
    assert light.rgb_color == (128, 64, 32) and light.color_temp_kelvin is None
    light._attr_color_mode = ColorMode.COLOR_TEMP
    assert light.rgb_color is None and light.color_temp_kelvin == 4000


@pytest.mark.parametrize("prefix_effect_names", [False, True])
def test_h8604_default_selectors_expose_scenes_music_and_video(prefix_effect_names):
    model = "H8604"
    profile = device_profile(model, 1, 1)
    entries = effect_selector_entries(
        model,
        frozenset(default_effect_categories(model)),
        (),
        prefix_effect_names=prefix_effect_names,
        native_categories=frozenset(default_effect_categories(model)),
        profile=profile,
    )

    assert default_effect_families(model) == {"scenes", "music", "video"}
    assert {entry.value for entry in entries if entry.source == "scene"} == set(MODEL_SCENES[model])
    assert {entry.value for entry in entries if entry.source == "music"} == set(profile.music_modes)
    assert {entry.value for entry in entries if entry.source == "video"} == {"movie"}
    qualified_sources = (
        {"Scene: Movie": "scene", "Video: Movie": "video"}
        if prefix_effect_names
        else {"Movie [Scene]": "scene", "Movie [Video]": "video"}
    )
    assert qualified_sources.keys() <= {entry.display_label for entry in entries}
    for label, source in qualified_sources.items():
        assert resolve_effect_selector(entries, label).source == source
    assert resolve_effect_selector(entries, "Movie").source == "video"
    assert resolve_effect_selector(entries, "Scene: Movie").source == "scene"

    unavailable = effect_selector_entries(
        model,
        frozenset(default_effect_categories(model)),
        (),
        prefix_effect_names=prefix_effect_names,
        native_categories=frozenset(default_effect_categories(model)),
        profile=profile,
        video_modes=(),
    )

    assert resolve_effect_selector(unavailable, "Movie") is None
    scene_label = next(label for label, source in qualified_sources.items() if source == "scene")
    assert resolve_effect_selector(unavailable, scene_label).source == "scene"

    scene_only = effect_selector_entries(
        model,
        frozenset(default_effect_categories(model)),
        (),
        prefix_effect_names=prefix_effect_names,
        native_categories=frozenset(default_effect_categories(model)) - {"video"},
        profile=profile,
        video_modes=(),
    )
    assert resolve_effect_selector(scene_only, "Movie").source == "scene"


def test_h60b2_music_selector_labels_do_not_collide_with_firefly_scene():
    profile = device_profile("H60B2", 1, 1)
    entries = effect_selector_entries(
        "H60B2",
        frozenset(default_effect_categories("H60B2")),
        (),
        prefix_effect_names=False,
        native_categories=frozenset(default_effect_categories("H60B2")),
        profile=profile,
    )
    labels = [entry.display_label.casefold() for entry in entries]
    assert len(labels) == len(set(labels))
    assert not any("[Scene]" in entry.display_label or "[Reactive]" in entry.display_label for entry in entries)
    for label, expected_value in (
        ("Stippling", "stippling"),
        ("Spectrum", "stippling"),
        ("Colourful", "colourful"),
        ("Energetic", "colourful"),
        ("Luminous", "luminous"),
        ("Firefly [Reactive]", "luminous"),
    ):
        resolved = resolve_effect_selector(entries, label)
        assert resolved is not None
        assert resolved.source == "music"
        assert resolved.value == expected_value
    firefly = resolve_effect_selector(entries, "Firefly")
    assert firefly is not None
    assert firefly.source == "scene"
    assert firefly.value == "firefly"


@pytest.mark.parametrize(
    ("model", "music_checks", "scene_checks"),
    [
        (
            "H60B0",
            (
                ("Stippling", "stippling"),
                ("Spectrum", "stippling"),
                ("Flowing Light", "flowing_light"),
                ("Flow [Reactive]", "flowing_light"),
                ("Luminous", "luminous"),
                ("Firefly [Reactive]", "luminous"),
                ("Shiny", "shiny"),
            ),
            (("Flow", "flow"), ("Firefly", "firefly")),
        ),
        (
            "H607C",
            (
                ("Touching", "touching"),
                ("Native 115", "touching"),
                ("Luminous", "luminous"),
                ("Shiny", "luminous"),
                ("Fantasy", "fantasy"),
                ("Magic", "fantasy"),
                ("Stippling", "stippling"),
                ("Colour Dots", "stippling"),
                ("Paired", "paired"),
            ),
            (),
        ),
    ],
)
def test_h60b0_and_h607c_music_selector_labels_avoid_scene_collisions_and_keep_aliases(
    model, music_checks, scene_checks
):
    profile = device_profile(model, 1, 1)
    entries = effect_selector_entries(
        model,
        frozenset(default_effect_categories(model)),
        (),
        prefix_effect_names=False,
        native_categories=frozenset(default_effect_categories(model)),
        profile=profile,
    )
    labels = [entry.display_label.casefold() for entry in entries]
    assert len(labels) == len(set(labels))
    assert not any("[Scene]" in entry.display_label or "[Reactive]" in entry.display_label for entry in entries)
    for label, expected_value in music_checks:
        resolved = resolve_effect_selector(entries, label)
        assert resolved is not None
        assert resolved.source == "music"
        assert resolved.value == expected_value
    for label, expected_value in scene_checks:
        resolved = resolve_effect_selector(entries, label)
        assert resolved is not None
        assert resolved.source == "scene"
        assert resolved.value == expected_value


@pytest.mark.parametrize(
    ("model", "label", "expected_value"),
    [
        ("H60B2", "Firefly", "luminous"),
        ("H60B0", "Flow", "flowing_light"),
        ("H60B0", "Firefly", "luminous"),
    ],
)
def test_reactive_only_config_retains_bare_legacy_music_aliases_without_scenes(model, label, expected_value):
    profile = device_profile(model, 1, 1)
    entries = effect_selector_entries(
        model,
        frozenset({"reactive"}),
        (),
        prefix_effect_names=False,
        native_categories=frozenset({"reactive"}),
        profile=profile,
    )
    resolved = resolve_effect_selector(entries, label)
    assert resolved is not None
    assert resolved.source == "music"
    assert resolved.value == expected_value


@pytest.mark.parametrize("remembered", [ColorMode.RGB, ColorMode.COLOR_TEMP])
def test_active_effect_reports_brightness_and_keeps_remembered_colour(light, mock_coordinator, remembered):
    mock_coordinator.is_on = True
    mock_coordinator.brightness_pct = 50
    mock_coordinator.rgb_color = (128, 64, 32)
    mock_coordinator.color_temp_kelvin = 4000
    mock_coordinator.color_mode = ParsedMode.COLOUR
    light._attr_color_mode = remembered
    expected = (
        {"rgb_color": (128, 64, 32), "color_temp_kelvin": None}
        if remembered is ColorMode.RGB
        else {"rgb_color": None, "color_temp_kelvin": 4000}
    )
    assert light.color_mode is remembered
    assert (light.rgb_color, light.color_temp_kelvin) == tuple(expected.values())

    mock_coordinator.color_mode = ParsedMode.SCENE
    mock_coordinator.effect = "rainbow"
    assert light.color_mode is ColorMode.BRIGHTNESS
    assert light.rgb_color is None and light.color_temp_kelvin is None
    attrs = light.state_attributes
    assert attrs["color_mode"] is ColorMode.BRIGHTNESS
    assert attrs["brightness"] == 128
    assert attrs["rgb_color"] is None and attrs["color_temp_kelvin"] is None
    assert light.extra_restore_state_data is None

    # A colour or Kelvin write clears the effect; the remembered mode and values return.
    mock_coordinator.color_mode = ParsedMode.COLOUR
    mock_coordinator.effect = None
    assert light.color_mode is remembered
    assert (light.rgb_color, light.color_temp_kelvin) == tuple(expected.values())


@pytest.mark.parametrize(
    ("mode", "mode_values"),
    [
        (ParsedMode.DIY, {"diy_code": 32}),
        (ParsedMode.SCENE, {"scene_code": 999, "unknown_scene_code": 999}),
    ],
)
def test_unnamed_dynamic_readback_hides_initial_colour(light, mock_coordinator, mode, mode_values):
    mock_coordinator.model = "H617C"
    mock_coordinator.profile = MODEL_PROFILES["H617C"]
    mock_coordinator.is_on = True
    mock_coordinator.brightness_pct = 90
    mock_coordinator.rgb_color = (255, 255, 255)
    mock_coordinator.rgb_color_source = "initial"
    mock_coordinator.color_mode = mode
    for key, value in mode_values.items():
        setattr(mock_coordinator, key, value)
    mock_coordinator.effect = None
    light._attr_color_mode = ColorMode.RGB

    assert light.effect == "off"
    assert light.color_mode is ColorMode.RGB
    assert light.state_attributes["color_mode"] is ColorMode.RGB
    assert light.rgb_color is None and light.color_temp_kelvin is None

    mock_coordinator.color_mode = ParsedMode.UNKNOWN
    mock_coordinator.diy_code = None
    mock_coordinator.scene_code = None
    mock_coordinator.unknown_scene_code = None
    assert light.color_mode is ColorMode.RGB

    mock_coordinator.color_mode = ParsedMode.COLOUR
    mock_coordinator.rgb_color = (10, 20, 30)
    mock_coordinator.rgb_color_source = "observed"
    assert light.color_mode is ColorMode.RGB
    assert light.rgb_color == (10, 20, 30)


def test_confirmed_dynamic_readback_preserves_brightness_after_static_write_failure(light, mock_coordinator):
    mock_coordinator.is_on = True
    mock_coordinator.color_mode = ParsedMode.SCENE
    mock_coordinator.effect = None
    mock_coordinator.scene_code = 999
    mock_coordinator.brightness_pct = 42
    mock_coordinator._failed_static_color_write = True
    mock_coordinator._unconfirmed_state_fields = {"color"}
    light._attr_color_mode = ColorMode.RGB

    assert light.color_mode is ColorMode.RGB
    assert light.state_attributes["brightness"] == 107
    assert light.rgb_color is None and light.color_temp_kelvin is None


def test_unnamed_dynamic_readback_does_not_persist_static_colour(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.SCENE
    mock_coordinator.effect = None
    mock_coordinator.scene_code = 999
    mock_coordinator.rgb_color = (12, 34, 56)
    mock_coordinator.rgb_color_source = "retained"
    light._attr_color_mode = ColorMode.RGB

    assert light.rgb_color is None
    assert light.extra_restore_state_data is None


@pytest.mark.parametrize("source", ["saved", "unknown", "template", "stale_saved"])
async def test_effect_preflight_precedes_light_side_effects(hass, mock_coordinator, monkeypatch, source):
    backend = await EffectBackend.async_create(hass)
    supersede = AsyncMock()
    monkeypatch.setattr(backend.preview, "async_supersede_device", supersede)
    item = LibraryItem.new("Saved", SingleEffect(0, 0, 50, ((255, 0, 0),)))
    await backend.library.async_create(item)
    entity = GoveeBLELight(mock_coordinator, config_entry_id="entry-a", effect_backend=backend)
    entity.async_write_ha_state = MagicMock()
    selector = "Saved"
    if source == "unknown":
        selector = "Not an effect"
    elif source == "template":
        selector = "Rhythm [Music]"
        content = MusicProfile("H617A", "rhythm", 50, parameters={"unsupported": 1})
        await backend.template_defaults.async_set(
            CatalogueTemplateDefault(
                config_entry_id="entry-a",
                model="H617A",
                template_id="template:music:rhythm",
                content=content,
                updated_at="2026-08-27T00:00:00Z",
            )
        )
    else:
        catalogue = MODEL_EFFECT_CATALOGUES["H617A"]
        monkeypatch.setitem(MODEL_EFFECT_CATALOGUES, "H617A", replace(catalogue, palette_min=2))
        if source == "stale_saved":
            monkeypatch.setattr(entity, "_saved_effect", lambda _name: item)
    before = (mock_coordinator.is_on, mock_coordinator.brightness_pct, mock_coordinator.rgb_color)
    control = MagicMock(side_effect=AssertionError("ineligible requests must not acquire user control"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.light.async_control_intent", control)
    with pytest.raises((HomeAssistantError, ValueError)):
        await entity.async_turn_on(effect=selector, brightness=100)
    supersede.assert_not_awaited()
    control.assert_not_called()
    mock_coordinator.send_command.assert_not_awaited()
    mock_coordinator.async_write_effect_sequence.assert_not_awaited()
    entity.async_write_ha_state.assert_not_called()
    assert (mock_coordinator.is_on, mock_coordinator.brightness_pct, mock_coordinator.rgb_color) == before
    assert not mock_coordinator._control_arbiter.locked()


@pytest.mark.parametrize("saved", [False, True])
async def test_video_firmware_preflight_preserves_prepared_effect_boundary(
    hass, mock_h6199_coordinator, monkeypatch, saved
):
    from custom_components.ha_govee_led_ble.const import VideoFirmwareCondition

    coordinator = mock_h6199_coordinator
    coordinator.profile = replace(
        coordinator.profile,
        video_firmware_conditions=(VideoFirmwareCondition("white_balance", "subordinate_21_version", "9.08.07"),),
    )
    backend = await EffectBackend.async_create(hass)
    supersede = AsyncMock()
    monkeypatch.setattr(backend.preview, "async_supersede_device", supersede)
    content = VideoProfile("H6199", "movie", True, 50, False, 50, 17, None, None)
    if saved:
        await backend.library.async_create(LibraryItem.new("Gated", content))
        selector = "Gated"
    else:
        await backend.template_defaults.async_set(
            CatalogueTemplateDefault(
                config_entry_id="entry-a",
                model="H6199",
                template_id="template:video:movie",
                content=content,
                updated_at="2026-08-27T00:00:00Z",
            )
        )
        selector = "Video: Movie"
    entity = GoveeBLELight(coordinator, config_entry_id="entry-a", effect_backend=backend)
    control = MagicMock(side_effect=AssertionError("firmware rejection must precede user control"))
    monkeypatch.setattr("custom_components.ha_govee_led_ble.light.async_control_intent", control)
    with pytest.raises((HomeAssistantError, ValueError)):
        await entity.async_turn_on(effect=selector, brightness=100)
    supersede.assert_not_awaited()
    control.assert_not_called()
    coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize("firmware_ready", [False, True])
async def test_h8604_bare_movie_does_not_fall_back_to_scene_while_video_is_unready(
    hass, mock_coordinator, firmware_ready, monkeypatch
):
    mock_coordinator.model = "H8604"
    mock_coordinator.profile = device_profile("H8604", 2, 1)
    mock_coordinator.pact_type = 2
    mock_coordinator.pact_code = 1
    mock_coordinator.effect_families = frozenset({"scenes", "music", "video"})
    mock_coordinator.effect_categories = frozenset(default_effect_categories("H8604"))
    mock_coordinator.subordinate_20_version = "2.02.11" if firmware_ready else None
    mock_coordinator.subordinate_21_version = "2.01.11" if firmware_ready else None
    mock_coordinator.identity_fields_confirmed = MagicMock(return_value=firmware_ready)
    backend = await EffectBackend.async_create(hass)
    await backend.template_defaults.async_set(
        CatalogueTemplateDefault(
            config_entry_id="entry-a",
            model="H8604",
            template_id="template:video:movie",
            content=VideoProfile(
                "H8604",
                "movie",
                False,
                50,
                False,
                50,
                None,
                None,
                None,
                color_calibration=(10, 20, 30, 40),
            ),
            updated_at="2026-12-01T00:00:00Z",
        )
    )
    entity = GoveeBLELight(mock_coordinator, config_entry_id="entry-a", effect_backend=backend)
    entity._async_supersede_preview = AsyncMock()
    entity._async_turn_on = AsyncMock()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.light.async_preflight_compiled_profile",
        AsyncMock(return_value=SimpleNamespace(require_current=MagicMock())),
    )

    entries = entity._selector_entries()
    assert resolve_effect_selector(entries, "Scene: Movie").source == "scene"
    if firmware_ready:
        await entity.async_turn_on(effect="Movie")
        prepared = entity._async_turn_on.await_args.kwargs["prepared_effect"]
        assert prepared.func is async_apply_compiled_profile
        assert isinstance(prepared.args[1], CompiledVideoProfile)
        entity._async_turn_on.assert_awaited_once()
        mock_coordinator._async_apply_native_scene_locked.assert_not_awaited()
    else:
        with pytest.raises(ServiceValidationError) as exc:
            await entity.async_turn_on(effect="Movie")
        assert exc.value.translation_key == "unknown_effect"
        entity._async_turn_on.assert_not_awaited()
        mock_coordinator._async_apply_native_scene_locked.assert_not_awaited()


async def test_h6076_exposes_scenes_and_legacy_music_before_firmware_identity(mock_h6076_coordinator):
    light = GoveeBLELight(mock_h6076_coordinator)
    light.async_write_ha_state = MagicMock()

    assert light.supported_color_modes == {ColorMode.RGB, ColorMode.COLOR_TEMP}
    assert light.min_color_temp_kelvin == 2700
    assert light.max_color_temp_kelvin == 6500
    assert "Rhythm" in light.effect_list
    assert "Torch" not in light.effect_list

    mock_h6076_coordinator.is_on = True
    mock_h6076_coordinator.async_set_segment_kelvin = AsyncMock()
    await light.async_turn_on(color_temp_kelvin=2000)
    # AA05 never echoes Kelvin on this lamp, so the write is confirmed from its segment pages.
    mock_h6076_coordinator.async_set_segment_kelvin.assert_awaited_once_with(
        build_color_temp(2700, "H6076"), requested_kelvin=2000, write_guard=ANY, on_write=ANY
    )
    mock_h6076_coordinator.send_command.assert_not_awaited()


async def test_qualified_h6076_projects_its_twelve_music_effects(mock_h6076_coordinator):
    coordinator = mock_h6076_coordinator
    coordinator.profile = device_profile("H6076", 1, 1, firmware="1.04.05")
    coordinator.effect_categories = frozenset({"reactive"})
    coordinator.effect_families = frozenset({"music"})
    coordinator.music_sensitivity = 99
    coordinator.is_on = True
    light = GoveeBLELight(coordinator)
    light.async_write_ha_state = MagicMock()
    assert light.min_color_temp_kelvin == 2200

    assert light.effect_list == [
        "off",
        "Beat",
        "Bounce",
        "Candy Crush",
        "Energetic",
        "Fusion",
        "Hopping",
        "Rhythm",
        "Separation",
        "Shiny",
        "Skittles",
        "Spray",
        "Torch",
    ]
    await light.async_turn_on(effect="Candy Crush")
    coordinator.async_select_music_slug.assert_awaited_once_with(
        "candy_crush", on_write=light._clear_active_effect_origin
    )


def test_hidden_scene_family_does_not_project_internal_scene_state(
    light,
    mock_coordinator,
) -> None:
    mock_coordinator.effect_families = frozenset()
    mock_coordinator.effect = "rainbow"

    assert light.effect_list == ["off"]
    assert light.effect == "off"


@pytest.mark.parametrize("on", [True, False])
async def test_power(light, mock_coordinator, on):
    await (light.async_turn_on() if on else light.async_turn_off())
    assert mock_coordinator.send_command.call_args.args == (build_power(on),)
    assert mock_coordinator.is_on is on


@pytest.mark.parametrize("operation", ["brightness", "power_on", "power_off"])
@pytest.mark.parametrize("mixed", [False, True])
async def test_write_only_control_completes_without_confirmation_or_retry(light, mock_coordinator, operation, mixed):
    readable = ReadDomain.POWER if operation == "brightness" else ReadDomain.BRIGHTNESS
    mock_coordinator.profile = ModelProfile(
        "Synthetic mixed read/write light",
        command_grammar="H617A",
        status_grammar="H617A",
        supports_rgb=True,
        read_domains=frozenset({readable}) if mixed else frozenset(),
    )
    mock_coordinator.is_on = operation != "power_on"
    mock_coordinator.refresh_state.side_effect = AssertionError("write-only controls must not query")
    revisions = dict(mock_coordinator._field_revisions)

    if operation == "brightness":
        await light.async_turn_on(brightness=128)
        packet = build_brightness(50)
        assert mock_coordinator.brightness_pct == 50
    else:
        on = operation == "power_on"
        await (light.async_turn_on() if on else light.async_turn_off())
        packet = build_power(on)
        assert mock_coordinator.is_on is on

    assert [call.args[0] for call in mock_coordinator.send_command.await_args_list] == [packet]
    mock_coordinator.refresh_state.assert_not_awaited()
    assert mock_coordinator._field_revisions == revisions
    light.async_write_ha_state.assert_called_once_with()


@pytest.mark.parametrize("domain", [ReadDomain.POWER, ReadDomain.BRIGHTNESS])
@pytest.mark.parametrize("replies", [(True,), (None,), (False, True), (False, None), (False, False)])
async def test_mixed_confirmation_keeps_readable_expectation_strict(light, mock_coordinator, domain, replies):
    mock_coordinator.profile = ModelProfile(
        "Synthetic mixed confirmation",
        command_grammar="H617A",
        status_grammar="H617A",
        read_domains=frozenset({domain}),
    )
    mock_coordinator.refresh_state.side_effect = replies
    retry = AsyncMock()
    kwargs = {"expected_on": False, "expected_brightness": 50, "retry_command": retry}

    if replies[-1] is not False:
        await light._refresh_with_retry(**kwargs)
    else:
        with pytest.raises(RuntimeError, match="Failed to confirm state"):
            await light._refresh_with_retry(**kwargs)

    expected = RefreshRequest(on=False) if domain is ReadDomain.POWER else RefreshRequest(brightness=50)
    assert [call.args[0] for call in mock_coordinator.refresh_state.await_args_list] == [expected] * len(replies)
    assert retry.await_count == len(replies) - 1


@pytest.mark.parametrize("operation", ["brightness", "power_on", "power_off"])
async def test_delivered_control_without_confirmation_is_not_replayed(light, mock_coordinator, operation):
    mock_coordinator.is_on = operation != "power_on"
    mock_coordinator.refresh_state.return_value = None
    if operation == "brightness":
        await light.async_turn_on(brightness=128)
        assert mock_coordinator.brightness_pct == 50
    else:
        on = operation == "power_on"
        await (light.async_turn_on() if on else light.async_turn_off())
        assert mock_coordinator.is_on is on
    assert mock_coordinator.send_command.await_count == 1
    assert mock_coordinator.refresh_state.await_count == 1
    light.async_write_ha_state.assert_called_once()


@pytest.mark.parametrize("operation", ["brightness", "power_on", "power_off"])
async def test_readable_control_confirmation_failure_retries_and_rolls_back(light, mock_coordinator, operation):
    mock_coordinator.is_on = operation != "power_on"
    before = (mock_coordinator.is_on, mock_coordinator.brightness_pct)
    mock_coordinator.refresh_state.return_value = False

    with pytest.raises(HomeAssistantError) as exc:
        if operation == "brightness":
            expected = RefreshRequest(brightness=50)
            await light.async_turn_on(brightness=128)
        else:
            on = operation == "power_on"
            expected = RefreshRequest(on=on)
            await (light.async_turn_on() if on else light.async_turn_off())

    assert exc.value.translation_key == ("device_command_failed" if operation == "power_off" else "partial_command")
    assert (mock_coordinator.is_on, mock_coordinator.brightness_pct) == before
    assert mock_coordinator.send_command.await_count == 2
    assert [call.args[0] for call in mock_coordinator.refresh_state.await_args_list] == [expected, expected]
    light.async_write_ha_state.assert_not_called()


@pytest.mark.parametrize("operation", ["brightness", "power_on", "power_off"])
async def test_write_only_control_transport_failure_still_rolls_back(light, mock_coordinator, operation):
    mock_coordinator.profile = ModelProfile("Synthetic write-only light", command_grammar="H617A", supports_rgb=True)
    mock_coordinator.is_on = operation != "power_on"
    before = (mock_coordinator.is_on, mock_coordinator.brightness_pct)
    mock_coordinator._client.write_gatt_char.side_effect = BleakError("transport failed")

    with pytest.raises(HomeAssistantError) as exc:
        if operation == "brightness":
            await light.async_turn_on(brightness=128)
        elif operation == "power_on":
            await light.async_turn_on()
        else:
            await light.async_turn_off()

    assert exc.value.translation_key == ("device_command_failed" if operation == "power_off" else "partial_command")
    assert (mock_coordinator.is_on, mock_coordinator.brightness_pct) == before
    mock_coordinator.send_command.assert_awaited_once()
    mock_coordinator.refresh_state.assert_not_awaited()
    light.async_write_ha_state.assert_not_called()


async def test_turn_on_variants(light, mock_coordinator):
    co = mock_coordinator

    async def _on(**kw):
        co.send_command.reset_mock()
        co.is_on = False
        await light.async_turn_on(**kw)
        return co.send_command.call_args_list

    await light.async_turn_on(brightness=128)
    c = co.send_command.call_args_list
    assert len(c) == 2 and c[1].args[0] == build_brightness(50)
    co.send_command.reset_mock()
    co.refresh_state.reset_mock()
    co.is_on = True
    await light.async_turn_on(brightness=128)
    assert co.send_command.call_count == 1
    assert co.send_command.call_args_list[0].args[0] == build_brightness(50)
    assert co.refresh_state.await_args.args[0].brightness == 50
    c = await _on(rgb_color=(255, 0, 128))
    assert len(c) == 2 and c[1].args[0] == build_color_rgb(255, 0, 128) and co.rgb_color == (255, 0, 128)
    c = await _on(color_temp_kelvin=4000)
    assert c[1].args[0] == build_color_temp(4000) and co.color_temp_kelvin == 4000
    assert light._attr_color_mode == ColorMode.COLOR_TEMP
    co.effect = "rainbow"
    await _on(color_temp_kelvin=5000)
    assert co.effect is None
    c = await _on(effect="rainbow")
    assert c[1].args[0] == build_h617a_scene(SCENES["rainbow"].code) and co.effect == "rainbow"
    c = await _on(effect="Candy")
    packets = [call.args[0] for call in c]
    assert packets[1][0] == 0xA3 and packets[-1] == build_h617a_scene(SCENES["candy"].code) and co.effect == "candy"
    c = await _on(effect="“candy”")
    packets = [call.args[0] for call in c]
    assert packets[1][0] == 0xA3 and packets[-1] == build_h617a_scene(SCENES["candy"].code) and co.effect == "candy"
    co.send_command.reset_mock()
    co.is_on = False
    await light.async_turn_on(effect="forest")
    packets = [call.args[0] for call in co.send_command.call_args_list]
    assert packets[0] == build_power(True)
    assert len(packets) > 2 and packets[1][0] == 0xA3 and packets[-1][0] == 0x33


async def test_mixed_colour_and_effect_request_finishes_in_effect_mode(light, mock_coordinator):
    mock_coordinator.is_on = True

    await light.async_turn_on(
        rgb_color=(12, 34, 56),
        effect="Rainbow",
    )

    assert mock_coordinator.rgb_color == (12, 34, 56)
    assert mock_coordinator.effect == "rainbow"
    assert light.effect == "Rainbow"


async def test_power_rollback(light, mock_coordinator, caplog):
    caplog.clear()
    mock_coordinator.send_command = AsyncMock(side_effect=[None, BleakError("fail")])
    with pytest.raises(HomeAssistantError) as turn_on:
        await light.async_turn_on(brightness=128)
    assert turn_on.value.translation_key == "device_command_failed"
    assert f"operation=GoveeBLELight model={mock_coordinator.model} failure=BleakError" in caplog.text
    assert mock_coordinator.address not in caplog.text
    assert mock_coordinator.is_on is False and mock_coordinator.brightness_pct == 100
    mock_coordinator.is_on = True
    cause = BleakError("private arbitrary error text")
    mock_coordinator.send_command = AsyncMock(side_effect=cause)
    caplog.clear()
    with pytest.raises(HomeAssistantError) as turn_off:
        await light.async_turn_off()
    assert turn_off.value.translation_key == "device_command_failed"
    assert turn_off.value.__cause__ is cause
    assert f"operation=GoveeBLELight model={mock_coordinator.model} failure=BleakError" in caplog.text
    assert f"Light command failed model={mock_coordinator.model} failure=BleakError at light.py:" in caplog.text
    assert "private arbitrary error text" not in caplog.text and mock_coordinator.address not in caplog.text
    assert mock_coordinator.is_on is True


@pytest.mark.parametrize("model", ["H617A", "H6199"])
@pytest.mark.parametrize("reply", ["partial", "rgb", "matching_kelvin"])
async def test_failed_power_off_preserves_segment_colour_observation(hass, model, reply):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", model, configuration_url=None)
    if model == "H6199":
        coord.pact_type, coord.pact_code = 2, 1
        coord._confirmed_identity_fields.add("pact")
        coord._resolve_device_profile()
    coord.is_on = True
    coord._notify_callback(None, bytearray.fromhex("aa051501000000000000000000000000000000bb"))
    old_rgb = table_kelvin_rgb(4200)
    coord.install_static_color(rgb=old_rgb, kelvin=4200, source="restored")
    coord.mark_segment_state_restored([old_rgb] * 15, [100] * 15)
    revisions = dict(coord._field_revisions)
    entity = GoveeBLELight(coord)
    rgb = old_rgb if reply == "matching_kelvin" else (10, 20, 30)
    size = coord.profile.segment_group_size

    async def send(packet):
        assert packet == build_power(False, model)
        groups = 1 if reply == "partial" else coord.profile.segment_group_count
        for group in range(1, groups + 1):
            count = min(size, 15 - (group - 1) * size)
            payload = bytes((0xAA, 0xA5, group, *([50, *rgb] * count))).ljust(19, b"\x00")
            coord._notify_callback(None, bytearray(payload + bytes((xor_checksum(payload),))))
        raise BleakError("failed power-off after segment notification")

    coord.send_command = AsyncMock(side_effect=send)
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_off()

    assert coord.is_on is True
    assert coord.color_mode is ParsedMode.COLOUR
    assert coord._field_revisions["color_mode"] == revisions["color_mode"]
    assert coord._field_revisions.get("color_temp_kelvin", 0) == revisions.get("color_temp_kelvin", 0)
    assert coord.rgb_color == (old_rgb if reply == "partial" else rgb)
    assert coord.rgb_color_source == ("restored" if reply == "partial" else "segment")
    assert coord.color_temp_kelvin == (None if reply == "rgb" else 4200)
    assert coord.color_temp_kelvin_source == ("initial" if reply == "rgb" else "restored")
    assert entity.color_mode is (ColorMode.RGB if reply == "rgb" else ColorMode.COLOR_TEMP)
    assert coord.segment_colors == [old_rgb if reply == "partial" else rgb] * 15
    assert coord.segment_brightness == [100 if reply == "partial" else 50] * 15
    assert coord.segment_state_source == ("restored" if reply == "partial" else "observed")
    assert coord._field_revisions.get("rgb_color", 0) == (0 if reply == "partial" else 1)
    if reply == "partial":
        assert coord._segment_groups_observed == {1}
        assert coord._segment_query_colors is not None
        assert coord._segment_query_colors[:size] == [rgb] * size


@pytest.mark.parametrize("colour_request", [{"rgb_color": (200, 100, 50)}, {"color_temp_kelvin": 5000}])
@pytest.mark.parametrize("mode_reply", [False, True])
@pytest.mark.parametrize("observed_kelvin", [None, 4200])
async def test_failed_colour_after_brightness_preserves_latest_observation(
    hass, colour_request, mode_reply, observed_kelvin
):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url=None)
    coord.is_on = True
    static_reply = bytearray.fromhex("aa051501000000000000000000000000000000bb")
    coord._notify_callback(None, static_reply)
    entity = GoveeBLELight(coord)
    entity.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(attributes={"color_mode": ColorMode.COLOR_TEMP, "color_temp_kelvin": 4200})
    )
    await entity._async_restore_static_color()
    rgb = table_kelvin_rgb(4200) if observed_kelvin else (10, 20, 30)

    async def refresh(request):
        assert request.brightness == 39
        if mode_reply:
            coord._notify_callback(None, static_reply)
        for group in range(1, 6):
            payload = bytes((0xAA, 0xA5, group, *([50, *rgb] * 3))).ljust(19, b"\x00")
            coord._notify_callback(None, bytearray(payload + bytes((xor_checksum(payload),))))
        return True

    coord.refresh_state = AsyncMock(side_effect=refresh)
    coord.send_command = AsyncMock(side_effect=[None, BleakError("failed colour after brightness readback")])
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_on(brightness=100, **colour_request)

    assert coord.send_command.await_count == 2
    coord.refresh_state.assert_awaited_once()
    assert coord.rgb_color == rgb and coord.rgb_color_source == "segment"
    assert coord.color_temp_kelvin == observed_kelvin
    assert coord.color_temp_kelvin_source == ("restored" if observed_kelvin else "initial")
    assert coord.segment_colors == [rgb] * 15 and coord.segment_brightness == [50] * 15
    assert coord.segment_state_source == "observed"
    assert coord.segment_state_observed_at is not None
    assert coord.color_mode is ParsedMode.COLOUR
    assert coord.effect is None and coord.music_mode == coord.video_mode == "off"
    assert entity.color_mode is (ColorMode.COLOR_TEMP if observed_kelvin else ColorMode.RGB)
    assert coord._field_revisions["color_mode"] == (2 if mode_reply else 1)
    assert coord._field_revisions["rgb_color"] == 1
    assert coord._field_revisions.get("color_temp_kelvin", 0) == 0


def test_effect_lists(h6199_light, light, mock_coordinator, mock_h6199_coordinator):
    el = light.effect_list
    assert el[0] == "off"
    assert "Energetic [Scene]" in el and "Energetic [Reactive]" in el
    assert "Piano Keys" in el
    assert el[1:] == sorted(el[1:], key=lambda label: label.split(" [", 1)[0].casefold())
    h = h6199_light.effect_list
    assert h == ["off", "Game", "Movie"]

    mock_h6199_coordinator.effect_families = frozenset({"scenes", "music", "video"})
    h = h6199_light.effect_list
    assert "Sunrise" in h and "Rhythm" in h
    assert "Movie [Scene]" in h and "Movie [Video]" in h
    assert "Bloom" not in h and "Shiny" not in h
    assert "Forest" in h and "Aurora-A" in h

    mock_h6199_coordinator.prefix_effect_names = True
    h = h6199_light.effect_list
    assert h[:3] == ["off", "Video: Game", "Video: Movie"]
    assert h.index("Scene: Afternoon") < h.index("Reactive: Energetic")


def test_selector_projection_preserves_unique_aliases_and_rejects_built_in_ambiguity():
    h617x_categories = frozenset({"scenes", "effects", "multi_layered", "reactive", "advanced"})
    h617a = effect_selector_entries(
        "H617A",
        h617x_categories,
        (),
        prefix_effect_names=False,
    )
    assert resolve_effect_selector(h617a, "candlelight").source == "scene"
    assert resolve_effect_selector(h617a, "Music: Piano Keys").value == "piano_keys"
    assert resolve_effect_selector(h617a, "Energetic [Scene]").source == "scene"
    assert resolve_effect_selector(h617a, "Energetic [Reactive]").source == "music"
    with pytest.raises(EffectValidationError, match="ambiguous"):
        resolve_effect_selector(h617a, "Energetic")

    h617e = effect_selector_entries(
        "H617E",
        frozenset({"scenes", "effects", "multi_layered", "reactive", "advanced"}),
        (),
        prefix_effect_names=False,
    )
    assert resolve_effect_selector(h617e, "aurora").value == "aurora-a"
    assert resolve_effect_selector(h617e, "Scene: Aurora").value == "aurora-a"
    assert resolve_effect_selector(h617e, "Energetic [Scene]").value == "energetic-a"
    assert resolve_effect_selector(h617e, "flying").value == "flying"
    with pytest.raises(EffectValidationError, match="ambiguous"):
        resolve_effect_selector(h617e, "Energetic")
    for prefix_effect_names in (False, True):
        legacy = effect_selector_entries(
            "H617A",
            h617x_categories,
            (),
            prefix_effect_names=prefix_effect_names,
        )
        current = effect_selector_entries(
            "H617E",
            h617x_categories,
            (),
            prefix_effect_names=prefix_effect_names,
        )
        assert all(
            resolve_effect_selector(current, entry.display_label).source == "scene"
            for entry in legacy
            if entry.source == "scene"
        )

    h6199 = effect_selector_entries(
        "H6199",
        frozenset({"video", "scenes", "effects", "reactive", "advanced"}),
        (),
        prefix_effect_names=True,
    )
    labels = [entry.display_label for entry in h6199]
    assert labels[:2] == ["Video: Game", "Video: Movie"]
    assert resolve_effect_selector(h6199, "Video: Movie").source == "video"
    assert resolve_effect_selector(h6199, "Scene: Movie").source == "scene"
    with pytest.raises(EffectValidationError, match="ambiguous"):
        resolve_effect_selector(h6199, "Movie")


def test_transient_custom_disambiguates_grandfathered_saved_name():
    saved = LibraryItem.new(
        "Custom",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    entries = effect_selector_entries(
        "H617A",
        frozenset({"effects"}),
        (saved,),
        prefix_effect_names=False,
        active_custom=True,
    )

    assert [entry.display_label for entry in entries] == ["Custom [Effect]"]
    assert resolve_effect_selector(entries, "Custom [Effect]").item == saved


def test_same_category_native_and_saved_collisions_have_unique_display_values():
    saved = LibraryItem.new(
        "Energetic",
        MusicProfile("H617A", "energetic", 50),
    )
    entries = effect_selector_entries(
        "H617A",
        frozenset({"reactive"}),
        (saved,),
        prefix_effect_names=False,
    )

    energetic = [entry for entry in entries if entry.base_label == "Energetic"]
    assert [entry.display_label for entry in energetic] == [
        "Energetic [Reactive, Built-in]",
        "Energetic [Reactive, Saved]",
    ]
    assert resolve_effect_selector(entries, "Energetic [Reactive, Built-in]").source == "music"
    assert resolve_effect_selector(entries, "Energetic [Reactive, Saved]").item == saved


def test_generated_native_label_does_not_shadow_grandfathered_saved_name():
    saved = LibraryItem.new(
        "Energetic [Scene]",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    entries = effect_selector_entries(
        "H617A",
        frozenset({"scenes", "effects", "reactive"}),
        (saved,),
        prefix_effect_names=False,
    )
    matching = [entry for entry in entries if "Energetic [Scene" in entry.display_label]

    assert len({entry.display_label for entry in matching}) == len(matching)
    assert resolve_effect_selector(entries, "Energetic [Scene, Built-in]").source == "scene"
    assert resolve_effect_selector(entries, "Energetic [Scene] [Effect, Saved]").item == saved


def test_identity_qualified_labels_continue_until_the_namespace_is_unique():
    first = LibraryItem.new(
        "Energetic [Scene]",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    second = LibraryItem.new(
        "Energetic [Scene, Built-in]",
        SingleEffect(0, 0, 50, ((0, 255, 0),)),
    )
    third = LibraryItem.new(
        "Energetic [Scene, Built-in, scene:energetic]",
        SingleEffect(0, 0, 50, ((0, 0, 255),)),
    )
    entries = effect_selector_entries(
        "H617A",
        frozenset({"scenes", "effects", "reactive"}),
        (first, second, third),
        prefix_effect_names=False,
    )
    labels = [entry.display_label for entry in entries]

    assert len(labels) == len(set(map(str.casefold, labels)))
    assert all(resolve_effect_selector(entries, label) is not None for label in labels)


def test_saved_categories_remain_visible_when_native_families_are_narrower(
    mock_h6199_coordinator,
):
    saved_scene = LibraryItem.new(
        "Saved scene",
        BuiltinScene(CatalogueRef("H6199", 168, 150)),
    )
    saved_reactive = LibraryItem.new(
        "Saved reactive",
        MusicProfile("H6199", "rhythm", 50),
    )
    entries = effect_selector_entries(
        "H6199",
        frozenset({"video", "scenes", "reactive"}),
        (saved_scene, saved_reactive),
        prefix_effect_names=False,
        native_categories=frozenset({"video"}),
    )

    assert {"Saved scene", "Saved reactive"} <= {entry.display_label for entry in entries}

    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(
                    return_value=LibrarySnapshot((saved_scene, saved_reactive)),
                )
            ),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
            active_workspaces=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_h6199_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    backend.template_defaults = SimpleNamespace(generation=0, get=MagicMock(return_value=None))
    assert {"Saved scene", "Saved reactive"} <= set(entity.effect_list)


def test_h6179_selector_excludes_diy_items_that_require_explicit_approval():
    diy = LibraryItem.new(
        "Disposable DIY",
        TypedSingleDiyEffect("H6179", 0, 0, 50, ((255, 0, 0),)),
    )
    music = LibraryItem.new(
        "Saved music",
        MusicProfile("H6179", "mode_0", 50),
    )

    entries = effect_selector_entries(
        "H6179",
        frozenset({"effects", "reactive"}),
        (diy, music),
        prefix_effect_names=False,
    )

    assert [entry.item for entry in entries if entry.source == "saved"] == [music]


def test_always_custom_includes_saved_effects_with_no_enabled_categories(
    mock_coordinator,
):
    saved = LibraryItem.new(
        "Saved effect",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    mock_coordinator.effect_categories = frozenset()
    mock_coordinator.effect_families = frozenset()
    mock_coordinator.always_include_custom_effects = True
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot((saved,))),
            ),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
            active_workspaces=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    assert entity.effect_list == ["off", "Saved effect"]
    assert all(entry.source == "saved" for entry in entity._selector_entries())


def test_always_custom_keeps_active_saved_effect_in_state_and_list(
    mock_coordinator,
):
    saved = LibraryItem.new(
        "Saved effect",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    hint = SimpleNamespace(
        source_kind="saved_effect",
        item_id=saved.id,
        content_hash=saved.content_hash,
        observable_signature="custom:800",
    )
    mock_coordinator.effect_categories = frozenset()
    mock_coordinator.effect_families = frozenset()
    mock_coordinator.always_include_custom_effects = True
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 800
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot((saved,))),
            ),
            device_cache=SimpleNamespace(
                get=MagicMock(return_value=SimpleNamespace(active_effect=hint)),
            ),
            active_workspaces=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    assert entity.effect == "Saved effect"
    assert entity.effect in entity.effect_list


def test_always_custom_keeps_native_effects_category_gated() -> None:
    saved = LibraryItem.new(
        "Saved effect",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )

    entries = effect_selector_entries(
        "H617A",
        frozenset(),
        (saved,),
        prefix_effect_names=False,
        always_include_custom_effects=True,
    )

    assert [(entry.source, entry.display_label) for entry in entries] == [("saved", "Saved effect")]


def test_prefixes_depend_on_represented_categories() -> None:
    one_category = effect_selector_entries(
        "H617A",
        frozenset({"scenes", "effects"}),
        (),
        prefix_effect_names=True,
    )
    saved_effect = LibraryItem.new(
        "Saved effect",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    two_categories = effect_selector_entries(
        "H617A",
        frozenset({"scenes"}),
        (saved_effect,),
        prefix_effect_names=True,
        always_include_custom_effects=True,
    )

    assert "Birthday" in {entry.display_label for entry in one_category}
    assert "Scene: Birthday" in {entry.display_label for entry in two_categories}
    assert "Effect: Saved effect" in {entry.display_label for entry in two_categories}


@pytest.mark.parametrize("static", [False, True])
async def test_saved_effects_are_compatible_reactive_and_lock_safe(
    mock_coordinator,
    static,
):
    if static:
        mock_coordinator.profile = replace(mock_coordinator.profile, supports_custom_effects=False)
        mock_coordinator.async_admit_effect_selection = AsyncMock(
            side_effect=AssertionError("Static RGB is not an effect")
        )
    saved = LibraryItem.new(
        "My Effect",
        StaticRgbComposition(((255, 0, 0),) * 15) if static else SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    incompatible = LibraryItem.new(
        "Movie profile",
        VideoProfile(
            "H6199",
            "movie",
            True,
            100,
            False,
            100,
            10,
            RelativeBrightness(100, 100, 100, 100),
            False,
        ),
    )
    listener = None

    def subscribe(callback):
        nonlocal listener
        listener = callback
        return MagicMock()

    @asynccontextmanager
    async def saved_effect_for_apply(*_args, **_kwargs):
        assert not mock_coordinator._control_arbiter.locked()
        yield saved

    async def apply_saved_effect(*_args, **_kwargs):
        assert mock_coordinator._control_arbiter.locked()

    application = SimpleNamespace(
        library_snapshot=MagicMock(
            return_value=LibrarySnapshot((saved, incompatible)),
        ),
        subscribe_library=MagicMock(side_effect=subscribe),
        saved_effect_for_apply=saved_effect_for_apply,
    )
    apply_saved = AsyncMock(side_effect=apply_saved_effect)
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=application,
            engine=SimpleNamespace(async_apply_saved=apply_saved),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()

    assert "My Effect" in entity.effect_list
    assert "Movie profile" not in entity.effect_list

    await entity.async_turn_on(effect="my effect")

    apply_saved.assert_awaited_once_with(
        mock_coordinator,
        saved,
        config_entry_id="entry-a",
        updated_at=apply_saved.await_args.kwargs["updated_at"],
        compiled=apply_saved.await_args.kwargs["compiled"],
    )
    if static:
        mock_coordinator.send_command.assert_awaited_once_with(build_power(True), write_guard=ANY, on_write=ANY)
    else:
        mock_coordinator.send_command.assert_awaited_once_with(build_power(True))
    assert mock_coordinator.is_on is True

    assert listener is None
    late_saved = LibraryItem.new(
        "Late Effect",
        StaticRgbComposition(((0, 255, 0),) * 15) if static else SingleEffect(0, 0, 50, ((0, 255, 0),)),
    )
    application.library_snapshot.return_value = LibrarySnapshot((saved, incompatible, late_saved))
    entity._async_restore_static_color = AsyncMock()
    entity._async_restore_segments = AsyncMock()
    entity.async_on_remove = MagicMock()
    with patch(
        "custom_components.ha_govee_led_ble.entity.GoveeBLEEntity.async_added_to_hass",
        new_callable=AsyncMock,
    ):
        await entity.async_added_to_hass()
    assert listener is not None
    assert "Late Effect" in entity.effect_list

    listener(LibrarySnapshot(()))

    assert "My Effect" not in entity.effect_list
    entity.async_write_ha_state.assert_called()


def test_active_saved_effect_uses_current_name_only_for_matching_content(
    mock_coordinator,
):
    saved = LibraryItem.new(
        "Original name",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    renamed = replace(
        saved,
        version=2,
        name="Renamed effect",
        updated_at="2026-08-17T00:00:01+00:00",
    )
    hint = SimpleNamespace(
        source_kind="saved_effect",
        item_id=saved.id,
        content_hash=saved.content_hash,
        observable_signature="custom:800",
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(
                    return_value=LibrarySnapshot((renamed,)),
                )
            ),
            device_cache=SimpleNamespace(
                get=MagicMock(
                    return_value=SimpleNamespace(active_effect=hint),
                )
            ),
            active_workspaces=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 800

    assert entity.effect == "Renamed effect"

    mock_coordinator.diy_code = None
    mock_coordinator.effect = "forest"
    assert entity.effect == "Forest"

    mock_coordinator.effect = None
    assert entity.effect == "off"

    mock_coordinator.unknown_scene_code = 800
    mock_coordinator.scene_code = 800
    assert entity.effect == "off"

    mock_coordinator.unknown_scene_code = None
    mock_coordinator.scene_code = None
    mock_coordinator.diy_code = 800

    backend.active_workspaces.get.return_value = SimpleNamespace(
        model="H617A",
        content=saved.content,
        observable_signature="custom:800",
    )
    assert entity.effect == "Custom"
    backend.active_workspaces.get.return_value = None

    changed = replace(
        renamed,
        version=3,
        content=SingleEffect(0, 0, 60, ((255, 0, 0),)),
        updated_at="2026-08-17T00:00:02+00:00",
        content_hash="",
    )
    entity._library_updated(LibrarySnapshot((changed,)))

    assert entity.effect == "off"


@pytest.mark.parametrize("selector", ["diy", "scene"])
async def test_workspace_identity_agrees_between_device_payload_and_light_effect(
    hass: HomeAssistant,
    mock_coordinator,
    selector,
) -> None:
    deployments = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    cache = EffectDeviceCache(InMemoryVersionedDocumentStore())
    active_workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await deployments.async_load()
    await cache.async_load()
    await active_workspaces.async_load()
    sena = LibraryItem.new(
        "Sena",
        SingleEffect(9, 9, 50, ((255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255))),
    )
    await deployments.async_put(
        DeploymentRecord(
            operation_id=uuid4(),
            config_entry_id="entry-a",
            diy_code=24,
            phase=DeploymentPhase.CONFIRMED,
            compiler_version=1,
            artifact_sha256=sha256(b"sena").hexdigest(),
            updated_at="2026-08-26T00:00:00Z",
            target_mode="custom",
            source_kind="saved_effect",
            selector_label=sena.name,
            source_origin_kind=sena.origin.kind.value,
            source_content_hash=sena.content_hash,
            item_id=sena.id,
            item_version=sena.version,
            verification_confidence=ObservationConfidence.ACTIVATION_MATCH,
        ),
        expected_version=None,
    )
    workspace = ActiveEffectWorkspace(
        config_entry_id="entry-a",
        model="H617A",
        selector_label="Flow",
        content=SingleEffect(9, 9, 60, ((255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255))),
        origin=Origin(SourceKind.CATALOGUE_TEMPLATE, "h617a:flow:clockwise"),
        observable_signature="custom:24",
        updated_at="2026-08-26T00:01:00Z",
        generation=1,
    )
    active_workspaces.set(workspace)
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24 if selector == "diy" else None
    mock_coordinator.scene_code = 24 if selector == "scene" else None
    mock_coordinator.effect = None
    mock_coordinator.effect_categories = frozenset({"custom", "scenes"})
    engine = EffectDeploymentEngine(deployments, cache, active_workspaces)
    observed = engine.reconcile_current(
        mock_coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:02:00Z",
        refreshed=True,
    )
    preview_health = MagicMock()
    preview_health.to_dict.return_value = {}
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot((sena,))),
                target_compatibilities=lambda model, _profile, _presentation=None: {
                    str(sena.id): effect_compatibility_payload(sena, model, mock_coordinator.profile)
                },
            ),
            device_cache=cache,
            active_workspaces=active_workspaces,
            engine=engine,
            preview=SimpleNamespace(health=MagicMock(return_value=preview_health)),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entry = SimpleNamespace(
        entry_id="entry-a",
        runtime_data=mock_coordinator,
        title="Govee H617A",
        options={},
    )

    payload = _device_payload(hass, backend, entry)

    assert observed.active_effect is None
    assert payload["active_state"]["active_effect"] is None
    if selector == "diy":
        assert payload["active_workspace"]["selector_label"] == "Flow"
        assert entity.effect == "Custom"
        assert entity.effect_list[:2] == ["off", "Custom"]
    else:
        assert payload["active_workspace"] is None
        assert entity.effect == "off"

    mock_coordinator.unknown_scene_code = None
    mock_coordinator.scene_code = None
    mock_coordinator.diy_code = 25
    engine.reconcile_current(
        mock_coordinator,
        config_entry_id="entry-a",
        observed_at="2026-08-26T00:03:00Z",
        refreshed=True,
    )
    suspended_payload = _device_payload(hass, backend, entry)

    assert suspended_payload["active_workspace"] is None
    assert active_workspaces.get("entry-a") == workspace


@pytest.mark.parametrize("signature", ["scene-code:2164", "scene:aurora"])
@pytest.mark.parametrize("effect", ["aurora-a", "racing game-a"])
@pytest.mark.parametrize("advanced", [False, True])
async def test_ambiguous_workspace_agrees_across_runtime_light_and_device(
    hass, mock_coordinator, monkeypatch, signature, effect, advanced
):
    deployments = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    cache = EffectDeviceCache(InMemoryVersionedDocumentStore())
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await deployments.async_load()
    await cache.async_load()
    await workspaces.async_load()
    legacy = next(scene for scene in SCENE_ENTRIES["H617A"] if scene.name == "Aurora")
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H617E",
        replace(MODEL_PROFILES["H617E"], advanced_scene_carrier=(legacy.scene_id, legacy.effect_id)),
    )
    workspace = ActiveEffectWorkspace(
        config_entry_id="entry-a",
        model="H617E",
        selector_label="Legacy Aurora",
        content=LayeredEffect(())
        if advanced
        else BuiltinScene(CatalogueRef("H617A", legacy.scene_id, legacy.effect_id)),
        origin=Origin(SourceKind.AUTHORED),
        observable_signature=signature,
        updated_at="2026-08-26T00:01:00Z",
        generation=1,
    )
    workspaces.set(workspace)
    record = DeploymentRecord(
        operation_id=uuid4(),
        config_entry_id="entry-a",
        diy_code=legacy.code,
        target_mode="scene",
        target_effect="aurora" if effect == "aurora-a" else effect,
        selector_label=effect,
        source_kind="snapshot",
        source_content_hash=workspace.content_hash,
        phase=DeploymentPhase.CONFIRMED,
        compiler_version=1,
        artifact_sha256=sha256(b"scene").hexdigest(),
        updated_at="2026-08-26T00:00:00Z",
    )
    await deployments.async_put(record, expected_version=None)
    mock_coordinator.model = "H617E"
    mock_coordinator.profile = MODEL_PROFILES["H617E"]
    mock_coordinator.is_on = True
    mock_coordinator.scene_code = legacy.code
    mock_coordinator.effect = effect
    engine = EffectDeploymentEngine(deployments, cache, workspaces)
    observed = engine.reconcile_current(
        mock_coordinator, config_entry_id="entry-a", observed_at="2026-08-26T00:02:00Z", refreshed=True
    )
    backend = SimpleNamespace(
        application=SimpleNamespace(
            library_snapshot=lambda: LibrarySnapshot(()), target_compatibilities=lambda *_args: {}
        ),
        device_cache=cache,
        active_workspaces=workspaces,
        engine=engine,
        preview=SimpleNamespace(health=MagicMock()),
    )
    entity = GoveeBLELight(mock_coordinator, config_entry_id="entry-a", effect_backend=backend)
    entry = SimpleNamespace(entry_id="entry-a", runtime_data=mock_coordinator, title="H617E", options={})
    payload = _device_payload(hass, backend, entry)
    matches = effect == "aurora-a"
    assert (payload["active_workspace"] is not None) is matches
    assert (entity.effect == "Custom") is matches
    assert observed.mode == "scene"
    assert observed.diy_code is None
    if not matches:
        assert observed.matched_operation_id == record.operation_id
        assert workspaces.get("entry-a") == workspace


def test_active_custom_remains_in_effect_list_when_categories_are_disabled(
    mock_coordinator,
):
    mock_coordinator.effect_categories = frozenset()
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
            active_workspaces=SimpleNamespace(
                get=MagicMock(
                    return_value=SimpleNamespace(
                        model="H617A",
                        content=SingleEffect(0, 0, 50, ((255, 0, 0),)),
                        observable_signature="custom:24",
                    )
                )
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    assert entity.effect == "Custom"
    assert entity.effect_list == ["off", "Custom"]


def test_active_custom_uses_the_advertised_namespace_for_saved_resolution(
    mock_coordinator,
):
    saved = LibraryItem.new(
        "Custom",
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
    )
    mock_coordinator.effect_categories = frozenset({"effects"})
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(
                    return_value=LibrarySnapshot((saved,)),
                ),
            ),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
            active_workspaces=SimpleNamespace(
                get=MagicMock(
                    return_value=SimpleNamespace(
                        model="H617A",
                        content=saved.content,
                        observable_signature="custom:24",
                    )
                )
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    assert "Custom [Effect]" in entity.effect_list
    assert entity._saved_effect("Custom [Effect]") == saved


async def test_direct_colour_control_clears_active_workspace(mock_coordinator):
    workspace = SimpleNamespace(
        model="H617A",
        content=SingleEffect(0, 0, 50, ((255, 0, 0),)),
        observable_signature="custom:24",
    )
    current_workspace = workspace
    active_workspaces = MagicMock()
    active_workspaces.get.side_effect = lambda _entry_id: current_workspace

    def clear_workspace(_entry_id):
        nonlocal current_workspace
        current_workspace = None
        return True

    active_workspaces.clear.side_effect = clear_workspace
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            active_workspaces=active_workspaces,
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    light = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    light.async_write_ha_state = MagicMock()

    assert light.effect == "Custom"

    await light.async_turn_on(rgb_color=(12, 34, 56))

    active_workspaces.clear.assert_called_once_with("entry-a")
    assert light.effect == "off"
    assert light.rgb_color == (12, 34, 56)


async def test_failed_foreground_control_preserves_active_workspace(mock_coordinator):
    workspace = SimpleNamespace(
        model="H617A",
        content=SingleEffect(0, 0, 50, ((255, 0, 0),)),
        observable_signature="custom:24",
    )
    active_workspaces = MagicMock()
    active_workspaces.get.return_value = workspace
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            active_workspaces=active_workspaces,
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    mock_coordinator.send_command = AsyncMock(side_effect=BleakError("failed"))
    light = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )

    with pytest.raises(HomeAssistantError):
        await light.async_turn_on(rgb_color=(12, 34, 56))

    active_workspaces.clear.assert_not_called()
    assert light.effect == "Custom"


async def test_custom_effect_selection_with_brightness_preserves_workspace(
    mock_coordinator,
):
    workspace = SimpleNamespace(
        model="H617A",
        content=SingleEffect(0, 0, 50, ((255, 0, 0),)),
        observable_signature="custom:24",
    )
    active_workspaces = MagicMock()
    active_workspaces.get.return_value = workspace
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            active_workspaces=active_workspaces,
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    light = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    light.async_write_ha_state = MagicMock()

    await light.async_turn_on(brightness=128, effect="Custom")

    active_workspaces.clear.assert_not_called()
    assert light.effect == "Custom"


async def test_brightness_only_control_preserves_active_workspace(
    mock_coordinator,
):
    workspace = SimpleNamespace(
        model="H617A",
        content=SingleEffect(0, 0, 50, ((255, 0, 0),)),
        observable_signature="custom:24",
    )
    active_workspaces = MagicMock()
    active_workspaces.get.return_value = workspace
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            active_workspaces=active_workspaces,
            preview=SimpleNamespace(async_supersede_device=AsyncMock()),
            device_cache=SimpleNamespace(get=MagicMock(return_value=None)),
        ),
    )
    mock_coordinator.is_on = True
    mock_coordinator.diy_code = 24
    light = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    light.async_write_ha_state = MagicMock()

    await light.async_turn_on(brightness=128)

    active_workspaces.clear.assert_not_called()
    assert light.effect == "Custom"


async def test_turn_on_scene_applies_and_clears_sticky(light, mock_coordinator):
    co = mock_coordinator
    co.is_on = True
    co.music_mode, co.video_mode = "rhythm", "off"
    co.diy_code = 0xF0
    await light.async_turn_on(effect="rainbow")
    sent = [call.args[0] for call in co.send_command.call_args_list]
    scene = SCENES["rainbow"]
    assert sent == build_native_scene_packets("H617A", scene)
    assert co.effect == "rainbow"
    assert co.diy_code is None
    assert co.music_mode == "off" and co.video_mode == "off"


async def test_effect_off_uses_complete_recovery_instead_of_aggregate_colour(light, mock_coordinator):
    mock_coordinator.is_on = True
    mock_coordinator.effect = "rainbow"
    mock_coordinator._pre_mode_snapshot = mock_coordinator.capture_effect_control_state.return_value
    mock_coordinator.rgb_color = (12, 34, 56)
    mock_coordinator.segment_colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)] * 5
    mock_coordinator.unknown_scene_code = 800
    mock_coordinator.async_preflight_static_off.return_value = None

    await light.async_turn_on(effect="off")

    mock_coordinator.async_prepare_static_recovery.assert_called_once_with(None, brightness_pct=None)
    mock_coordinator.async_restore_pre_mode.assert_awaited_once_with(
        mock_coordinator.async_prepare_static_recovery.return_value.__aenter__.return_value
    )
    mock_coordinator.send_command.assert_not_awaited()


async def test_effect_off_without_baseline_rejects_before_combined_mutations(hass):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url=None)
    coord.send_command = AsyncMock()
    coord.refresh_state = AsyncMock(return_value=None)
    entity = GoveeBLELight(coord)
    entity._async_supersede_preview = AsyncMock()
    admission = coord._control_arbiter.admit_preview()
    with pytest.raises(HomeAssistantError) as error:
        await entity.async_turn_on(effect="off", brightness=100)
    assert error.value.translation_key == "recovery_not_ready"
    coord.send_command.assert_not_awaited()
    entity._async_supersede_preview.assert_not_awaited()
    assert admission.is_current


async def test_turn_on_scene_uses_the_device_stored_default(mock_coordinator):
    scene = MODEL_SCENES["H617A"]["forest"]
    scene_default = NativeSceneDefault(
        config_entry_id="entry-a",
        scene_id=scene.scene_id,
        effect_id=scene.effect_id,
        updated_at="2026-08-17T00:00:00Z",
        canonical_body=b"\x00",
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            scene_defaults=SimpleNamespace(
                get=MagicMock(return_value=scene_default),
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()
    mock_coordinator.is_on = True

    await entity.async_turn_on(effect="forest")

    assert [call.args[0] for call in mock_coordinator.send_command.await_args_list] == build_native_scene_packets(
        "H617A",
        scene,
        canonical_body=scene_default.canonical_body,
    )


async def test_turn_on_h6159_palette_uses_authored_scene_selector(mock_coordinator):
    model = "H6159"
    mock_coordinator.model = model
    mock_coordinator.profile = MODEL_PROFILES[model]
    scene_name, scene = next(item for item in MODEL_SCENES[model].items() if item[1].scene_type == 1)
    scene_default = NativeSceneDefault(
        config_entry_id="entry-a",
        scene_id=scene.scene_id,
        effect_id=scene.effect_id,
        updated_at="2026-08-17T00:00:00Z",
        canonical_body=base64.b64decode(scene.param, validate=True),
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            scene_defaults=SimpleNamespace(
                get=MagicMock(return_value=scene_default),
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()
    mock_coordinator.is_on = True

    await entity.async_turn_on(effect=scene_name)

    assert [call.args[0] for call in mock_coordinator.send_command.await_args_list] == build_native_scene_packets(
        model,
        scene,
        canonical_body=scene_default.canonical_body,
        authored_palette=True,
    )


async def test_h6159_palette_leading_guard_rechecks_workflow(mock_coordinator, monkeypatch):
    model = "H6159"
    profile = MODEL_PROFILES[model]
    scene_name, scene = next(item for item in MODEL_SCENES[model].items() if item[1].scene_type == 1)
    scene_default = NativeSceneDefault(
        config_entry_id="entry-a",
        scene_id=scene.scene_id,
        effect_id=scene.effect_id,
        updated_at="2026-08-17T00:00:00Z",
        canonical_body=base64.b64decode(scene.param, validate=True),
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(library_snapshot=MagicMock(return_value=LibrarySnapshot(()))),
            scene_defaults=SimpleNamespace(get=MagicMock(return_value=scene_default)),
        ),
    )
    mock_coordinator.model = model
    mock_coordinator.profile = profile
    entity = GoveeBLELight(mock_coordinator, config_entry_id="entry-a", effect_backend=backend)
    guards: list[Callable[[], None]] = []
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.light.async_prepare_effect_profile",
        AsyncMock(return_value=profile),
    )

    await entity._prepare_effect(scene_name, effect_guards=guards)
    assert len(guards) == 1
    assert profile.effect_workflows is not None
    mock_coordinator.profile = replace(
        profile,
        effect_workflows=profile.effect_workflows - {"edited_palette_scenes"},
        authored_palette_scene_selector=None,
    )

    with pytest.raises(ValueError, match="does not support edited_palette_scenes"):
        guards[0]()


async def test_h6199_scene_disables_linked_music(h6199_light, mock_h6199_coordinator):
    co = mock_h6199_coordinator
    co.is_on = True
    co.effect_families = frozenset({"scenes"})
    await h6199_light.async_turn_on(effect="sunrise")
    sent = [call.args[0] for call in co.send_command.call_args_list]
    scene = MODEL_SCENES["H6199"]["sunrise"]
    assert sent == build_native_scene_packets("H6199", scene)
    assert sent[0][5:7] == b"\x00\x00"
    assert co.effect == "sunrise"


async def test_h6199_uploads_an_opted_in_scene(h6199_light, mock_h6199_coordinator):
    co = mock_h6199_coordinator
    co.is_on = True
    co.effect_families = frozenset({"scenes"})
    await h6199_light.async_turn_on(effect="forest")
    scene = MODEL_SCENES["H6199"]["forest"]
    assert [call.args[0] for call in co.send_command.await_args_list] == build_native_scene_packets("H6199", scene)


async def test_turn_on_unknown_effect_raises(light, mock_coordinator):
    mock_coordinator.is_on = True
    with pytest.raises(ServiceValidationError):
        await light.async_turn_on(effect="does not exist")


@pytest.mark.parametrize(
    "effect,slug", [("Music: Rhythm", "rhythm"), ("Music: Piano Keys", "piano_keys"), ("music: rhythm", "rhythm")]
)
async def test_turn_on_music_effect_is_first_class(light, mock_coordinator, effect, slug, monkeypatch):
    co = mock_coordinator
    co.music_sensitivity = 99
    co.is_on = True
    video_preflight = AsyncMock()
    monkeypatch.setattr("custom_components.ha_govee_led_ble.light.async_require_video_controls", video_preflight)
    await light.async_turn_on(effect=effect)
    co.async_select_music_slug.assert_awaited_once_with(slug, on_write=light._clear_active_effect_origin)
    video_preflight.assert_not_awaited()


async def test_turn_on_music_effect_uses_the_device_template_default(mock_coordinator):
    content = MusicProfile("H617A", "rhythm", 42, None, False, {})
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            template_defaults=SimpleNamespace(
                generation=0,
                get=MagicMock(return_value=SimpleNamespace(model="H617A", content=content)),
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()
    mock_coordinator.is_on = True

    with (
        patch(
            "custom_components.ha_govee_led_ble.light.async_apply_compiled_profile",
            new_callable=AsyncMock,
        ) as apply_profile,
        patch(
            "custom_components.ha_govee_led_ble.native_profile_controls.async_require_video_controls",
            side_effect=AssertionError("Music prerequisite writes must not qualify video controls"),
        ),
    ):
        await entity.async_turn_on(effect="Music: Rhythm", brightness=128)

    compiled = apply_profile.await_args.args[1]
    assert isinstance(compiled, CompiledMusicProfile)
    assert compiled.mode == "rhythm"
    assert compiled.sensitivity == 42
    backend.template_defaults.get.assert_called_once_with("entry-a", "template:music:rhythm")
    mock_coordinator.async_select_music_slug.assert_not_awaited()


async def test_invalid_music_selection_has_no_control_side_effects(light, mock_coordinator):
    mock_coordinator.music_sensitivity = True
    with patch.object(light, "_async_supersede_preview", new_callable=AsyncMock) as cancel:
        with pytest.raises(ValueError, match="sensitivity"):
            await light.async_turn_on(effect="Music: Rhythm", brightness=50)
        cancel.assert_not_awaited()
    mock_coordinator.send_command.assert_not_awaited()
    mock_coordinator.async_select_music_slug.assert_not_awaited()


@pytest.mark.parametrize("effect,mode", [("Video: Movie", "movie"), ("Video: Game", "game"), ("video: game", "game")])
async def test_turn_on_video_effect_is_first_class(h6199_light, mock_h6199_coordinator, effect, mode):
    from tests.test_h6199_capabilities import set_qualified_identity

    co = mock_h6199_coordinator
    set_qualified_identity(co)
    co.is_on = True
    co.video_full_screen = False
    co.video_saturation = 63
    co.video_sound_effects = True
    co.video_sound_effects_softness = 27
    co.refresh_state = AsyncMock(side_effect=[True, False, True])
    await h6199_light.async_turn_on(effect=effect)
    packet = build_video_mode(mode, False, 63, True, 27, "H6199")
    assert [call.args[0] for call in co.send_command.call_args_list] == [
        packet,
        packet,
    ]
    assert co.refresh_state.await_args_list[0].args[0].refresh_all
    for call in co.refresh_state.await_args_list[1:]:
        assert call.args[0].video_mode == mode
        assert call.args[0].video_full_screen is False
        assert call.args[0].video_saturation == 63
        assert call.args[0].video_sound_effects is True
        assert call.args[0].video_sound_effects_softness == 27
    assert co.video_mode == mode and co.effect is None


async def test_turn_on_video_effect_uses_the_device_template_default(mock_h6199_coordinator):
    from tests.test_h6199_capabilities import set_qualified_identity

    set_qualified_identity(mock_h6199_coordinator)
    content = VideoProfile(
        "H6199",
        "movie",
        False,
        63,
        True,
        27,
        10,
        RelativeBrightness(80, 70, 60, 50),
        True,
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot(())),
            ),
            template_defaults=SimpleNamespace(
                generation=0,
                get=MagicMock(return_value=SimpleNamespace(model="H6199", content=content)),
            ),
        ),
    )
    entity = GoveeBLELight(
        mock_h6199_coordinator,
        config_entry_id="entry-a",
        effect_backend=backend,
    )
    entity.async_write_ha_state = MagicMock()
    mock_h6199_coordinator.is_on = True

    async def refresh(request):
        for field in (
            "blank_screen_detection",
            "blank_screen_low_brightness_duration_seconds",
            "blank_screen_same_tone_duration_seconds",
        ):
            mock_h6199_coordinator._field_revisions[field] = mock_h6199_coordinator._field_revisions.get(field, 0) + 1
        return True

    mock_h6199_coordinator.refresh_state.side_effect = refresh

    with patch(
        "custom_components.ha_govee_led_ble.light.async_apply_compiled_profile",
        new_callable=AsyncMock,
    ) as apply_profile:
        await entity.async_turn_on(effect="Video: Movie")

    compiled = apply_profile.await_args.args[1]
    assert isinstance(compiled, CompiledVideoProfile)
    assert compiled.saturation == 63
    assert compiled.relative_brightness == (80, 70, 60, 50)
    backend.template_defaults.get.assert_called_with("entry-a", "template:video:movie")


async def test_h8604_saved_movie_preflights_blank_screen_before_turn_on_writes(hass, monkeypatch) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 1, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "1.00.00"
    coordinator.subordinate_21_version = "1.00.00"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator.is_on = False
    content = next(
        template.content
        for template in MODEL_EFFECT_CATALOGUES["H8604"].templates
        if isinstance(template.content, VideoProfile)
    )
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(library_snapshot=MagicMock(return_value=LibrarySnapshot(()))),
            template_defaults=SimpleNamespace(
                generation=0,
                get=MagicMock(return_value=SimpleNamespace(model="H8604", content=content)),
            ),
        ),
    )
    entity = GoveeBLELight(coordinator, config_entry_id="entry-a", effect_backend=backend)
    packets: list[bytes] = []
    client = MagicMock(is_connected=True)

    async def write_gatt_char(_uuid, packet, **_kwargs):
        packets.append(bytes(packet))

    client.write_gatt_char = AsyncMock(side_effect=write_gatt_char)
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))

    async def unanswered(request):
        assert "blank_screen" in request.display_settings
        await client.write_gatt_char(WRITE_UUID, build_blank_screen_query("H8604"), response=False)
        return False

    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(side_effect=unanswered))

    with pytest.raises(ValueError, match="video settings"):
        await entity.async_turn_on(effect="Video: Movie", brightness=128)

    assert packets == [build_blank_screen_query("H8604")]
    assert all(packet[:2] not in {b"\x33\x01", b"\x33\x04"} for packet in packets)


async def test_h8604_saved_item_reuses_video_preflight_after_brightness(hass, monkeypatch) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.subordinate_20_version = "1.00.00"
    coordinator.subordinate_21_version = "1.00.00"
    coordinator._confirmed_identity_fields.update(frozenset({"subordinate_20_version", "subordinate_21_version"}))
    coordinator.is_on = False
    coordinator.video_sensitivity = 50
    coordinator.video_hdmi_input = 1
    coordinator.video_color_calibration = (50, 50, 50)
    coordinator.hdmi_box_light = False
    coordinator.hdmi_box_brightness = 1
    coordinator.hdmi_box_automatic = False
    coordinator.hdmi_box_effect = 0
    coordinator.blank_screen = False
    coordinator.blank_screen_duration_seconds = 120
    coordinator.black_border = False
    for zone in coordinator.profile.video_brightness_zones:
        setattr(coordinator, f"relative_brightness_{zone}", 100)
    content = next(
        template.content
        for template in MODEL_EFFECT_CATALOGUES["H8604"].templates
        if isinstance(template.content, VideoProfile)
    )
    item = LibraryItem.new("Saved Movie", replace(content, black_border=True))
    refresh = AsyncMock(return_value=True)
    monkeypatch.setattr(coordinator, "refresh_state", refresh)
    client = MagicMock(is_connected=True)
    coordinator._client = client
    coordinator._notification_token = object()
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    from tests.test_effect_preview import _known_static_baseline

    monkeypatch.setattr(
        coordinator,
        "async_prepare_static_baseline",
        AsyncMock(return_value=_known_static_baseline(coordinator)),
    )

    @asynccontextmanager
    async def saved_effect_for_apply(*_args, **_kwargs):
        yield item

    engine_apply = AsyncMock(return_value=SimpleNamespace(phase=DeploymentPhase.CONFIRMED))
    backend = cast(
        EffectBackend,
        SimpleNamespace(
            application=SimpleNamespace(
                library_snapshot=MagicMock(return_value=LibrarySnapshot((item,))),
                saved_effect_for_apply=saved_effect_for_apply,
            ),
            engine=SimpleNamespace(async_apply_saved=engine_apply),
            template_defaults=SimpleNamespace(generation=0, get=MagicMock(return_value=None)),
        ),
    )
    entity = GoveeBLELight(coordinator, config_entry_id="entry-a", effect_backend=backend)
    turn_on = AsyncMock()
    monkeypatch.setattr(entity, "_async_turn_on", turn_on)

    await entity.async_turn_on(effect=item.name, brightness=128)

    turn_on.assert_awaited_once()
    engine_apply.assert_awaited_once()
    assert engine_apply.await_args is not None
    assert engine_apply.await_args.kwargs["prepared_video"] is not None
    assert refresh.await_count == 1


async def test_effect_reflects_active_video_mode(h6199_light, mock_h6199_coordinator):
    mock_h6199_coordinator.effect = None
    mock_h6199_coordinator.video_mode = "movie"
    assert h6199_light.effect == "Movie"
    mock_h6199_coordinator.video_mode = "game"
    assert h6199_light.effect == "Game"
    mock_h6199_coordinator.video_mode = "off"
    mock_h6199_coordinator.effect = "rainbow"
    assert h6199_light.effect == "off"


@pytest.fixture(params=["movie", "game"])
async def saved_video_light(hass, monkeypatch, request):
    mode = request.param
    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H6097", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = 2, 1
    coordinator._resolve_device_profile()
    coordinator.is_on = True
    coordinator.video_mode = mode
    coordinator.color_mode = ParsedMode.VIDEO
    coordinator.video_full_screen = True
    coordinator.video_saturation = 63
    coordinator.video_sound_effects = False
    coordinator.video_sound_effects_softness = 27
    coordinator._pre_mode_snapshot = PriorControlState(
        "colour",
        True,
        50,
        (10, 20, 30),
        static_rgb_known=True,
        segment_colors=((10, 20, 30),) * coordinator.profile.segment_count,
        segment_brightness=(100,) * coordinator.profile.segment_count,
        segment_brightness_observed=True,
        segment_kelvin=(0,) * coordinator.profile.segment_count,
        static_colour_observed=True,
    )
    client = MagicMock(is_connected=True, write_gatt_char=AsyncMock())
    coordinator._client = client
    monkeypatch.setattr(coordinator, "_ensure_connected", AsyncMock(return_value=client))
    monkeypatch.setattr(coordinator, "_renew_foreground_lease", lambda: None)

    async def refresh(request):
        if request.refresh_all or ReadDomain.BRIGHTNESS in (request.required_domains or frozenset()):
            for field in ("is_on", "brightness_pct", "color_mode"):
                coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        if ReadDomain.COLOUR_MODE in (request.required_domains or frozenset()):
            for field in (
                "video_full_screen",
                "video_saturation",
                "video_sound_effects",
                "video_sound_effects_softness",
            ):
                coordinator._field_revisions[field] = coordinator._field_revisions.get(field, 0) + 1
        return True

    monkeypatch.setattr(coordinator, "refresh_state", AsyncMock(side_effect=refresh))

    async def observe(expectations, **kwargs):
        return all(getattr(coordinator, field) == value for field, value in expectations.items())

    monkeypatch.setattr(coordinator, "async_observe_effect", AsyncMock(side_effect=observe))
    deployments = EffectDeploymentRepository(InMemoryVersionedDocumentStore())
    cache = EffectDeviceCache(InMemoryVersionedDocumentStore())
    workspaces = ActiveEffectWorkspaceRepository(InMemoryVersionedDocumentStore())
    await deployments.async_load()
    await cache.async_load()
    await workspaces.async_load()
    engine = EffectDeploymentEngine(deployments, cache, workspaces)
    item = LibraryItem.new(f"Saved {mode}", VideoProfile("H6097", mode, True, 63, False, 27, None, None, None))
    backend = SimpleNamespace(
        application=SimpleNamespace(library_snapshot=lambda: LibrarySnapshot((item,))),
        device_cache=cache,
        active_workspaces=workspaces,
        engine=engine,
        template_defaults=SimpleNamespace(generation=0, get=MagicMock(return_value=None)),
    )
    entity = GoveeBLELight(coordinator, config_entry_id="entry-a", effect_backend=backend)
    entity.async_write_ha_state = MagicMock()
    await engine.async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-26T00:00:00Z",
    )
    assert entity.effect == item.name
    client.write_gatt_char.reset_mock()
    return entity, coordinator, backend, item, client


@pytest.mark.parametrize("same_settings", [False, True])
async def test_native_video_label_supersedes_saved_copy_through_reconciliation_and_reload(
    saved_video_light, same_settings
):
    entity, coordinator, backend, item, client = saved_video_light
    mode = item.content.mode
    saturation = 63 if same_settings else 100
    native = replace(item.content, saturation=saturation)
    backend.template_defaults.get.side_effect = lambda _entry, template: (
        SimpleNamespace(model="H6097", content=native) if template == f"template:video:{mode}" else None
    )

    async def in_flight(_uuid, _packet, **kwargs):
        observed = backend.engine.reconcile_current(
            coordinator,
            config_entry_id="entry-a",
            observed_at="2026-08-26T00:01:00Z",
            refreshed=False,
        )
        assert observed.active_effect is None
        assert entity.effect == mode.capitalize()

    client.write_gatt_char.side_effect = in_flight
    await entity.async_turn_on(effect=mode.capitalize())
    assert coordinator.video_saturation == saturation
    await backend.device_cache.async_flush()
    backend.device_cache = EffectDeviceCache(backend.device_cache._store)
    await backend.device_cache.async_load()
    backend.engine = EffectDeploymentEngine(
        backend.engine._deployments, backend.device_cache, backend.active_workspaces
    )
    for _ in range(2):
        observed = backend.engine.reconcile_current(
            coordinator,
            config_entry_id="entry-a",
            observed_at="2026-08-26T00:02:00Z",
            refreshed=True,
        )
        assert observed.active_effect is None
        assert entity.effect == mode.capitalize()

    client.write_gatt_char.side_effect = None
    await backend.engine.async_apply_saved(
        coordinator,
        item,
        config_entry_id="entry-a",
        updated_at="2026-08-26T00:03:00Z",
    )
    assert entity.effect == item.name


@pytest.mark.parametrize("attempted", [False, True], ids=["final-guard-rejection", "physical-write-failure"])
async def test_native_profile_identity_changes_only_at_admitted_effect_packet(
    saved_video_light, monkeypatch, attempted
):
    entity, coordinator, backend, item, client = saved_video_light
    monkeypatch.setattr(coordinator, "_async_read_setting_fields", AsyncMock(return_value=False))
    coordinator.is_on = False
    original_validate = coordinator._validate_authorized_packet
    validations = 0

    def validate(packet, validator):
        nonlocal validations
        original_validate(packet, validator)
        if packet == build_video_mode(item.content.mode, True, 63, False, 27, "H6097"):
            validations += 1
            if validations == 2 and not attempted:
                raise ValueError("Final identity guard rejected the mode")

    monkeypatch.setattr(coordinator, "_validate_authorized_packet", validate)

    async def fail_mode(_uuid, packet, **kwargs):
        if packet == build_video_mode(item.content.mode, True, 63, False, 27, "H6097"):
            observed = backend.engine.reconcile_current(
                coordinator,
                config_entry_id="entry-a",
                observed_at="2026-08-26T00:01:00Z",
                refreshed=False,
            )
            assert observed.active_effect is None
            raise RuntimeError("Mode write interrupted")

    client.write_gatt_char.side_effect = fail_mode
    with pytest.raises(HomeAssistantError):
        await entity.async_turn_on(effect=item.content.mode.capitalize())
    assert validations == 2
    assert (backend.device_cache.get("entry-a").active_effect is None) is attempted
    assert client.write_gatt_char.await_count == (2 if attempted else 1)


@pytest.mark.parametrize("rejected", [False, True])
async def test_native_music_power_packet_does_not_supersede_saved_origin(saved_video_light, monkeypatch, rejected):
    entity, coordinator, backend, item, client = saved_video_light
    coordinator.effect_families = frozenset({"video", "music"})
    coordinator.effect_categories = frozenset({"video", "reactive"})
    coordinator.music_sensitivity = 42
    coordinator._music_calm = False
    coordinator.music_color = None
    selector = prepare_music_request("H6097", "rhythm", 42, None, False, {}, profile=coordinator.profile)[-1]
    validate_packet = coordinator._validate_authorized_packet
    validations = 0

    def validate(packet, validator):
        nonlocal validations
        validate_packet(packet, validator)
        if packet == selector:
            validations += 1
            if rejected and validations == 2:
                raise ValueError("Music identity changed before the selector")

    monkeypatch.setattr(coordinator, "_validate_authorized_packet", validate)

    async def observe_write(_uuid, packet, **kwargs):
        hint = backend.device_cache.get("entry-a").active_effect
        if packet == build_power(True, "H6097"):
            assert hint is not None and hint.item_id == item.id
        else:
            assert packet == selector and hint is None

    client.write_gatt_char.side_effect = observe_write
    if rejected:
        with pytest.raises(HomeAssistantError):
            await entity.async_turn_on(effect="Music: Rhythm")
    else:
        await entity.async_turn_on(effect="Music: Rhythm")
    assert validations == 2
    assert client.write_gatt_char.await_count == (1 if rejected else 2)
    assert (backend.device_cache.get("entry-a").active_effect is not None) is rejected


async def test_failed_live_profile_attempts_recovery_without_reviving_saved_origin(
    saved_video_light, hass, monkeypatch
):
    from tests.test_effect_preview import PreviewPhase, _manager, _open

    entity, coordinator, backend, item, client = saved_video_light
    monkeypatch.setattr(coordinator, "async_preview_preflight", AsyncMock())
    manager, _cache = await _manager(hass, monkeypatch, coordinator)
    manager._device_cache = backend.device_cache
    manager._active_workspaces = backend.active_workspaces
    owner = object()
    events = []
    session = _open(manager, owner, events)
    client.write_gatt_char.side_effect = RuntimeError("Interrupted Live write")
    try:
        await manager.async_queue_snapshot(
            session_id=session,
            owner=owner,
            config_entry_id="entry-a",
            sequence=1,
            updated_at="2026-08-26T00:01:00Z",
            item=replace(item, content=replace(item.content, saturation=80), content_hash=""),
        )
        await manager.async_wait_idle("entry-a")
        assert events[-1].phase is PreviewPhase.FAILED
        outcomes = await manager.async_cancel(session_id=session, owner=owner, config_entry_id="entry-a")
        assert [outcome.outcome.value for outcome in outcomes] == ["failed"]
        assert client.write_gatt_char.await_count == 2
        observed = backend.engine.reconcile_current(
            coordinator,
            config_entry_id="entry-a",
            observed_at="2026-08-26T00:02:00Z",
            refreshed=False,
        )
        assert observed.active_effect is None
        assert entity.effect != item.name
    finally:
        await manager.async_shutdown()


def test_registers_light_services_during_integration_setup():
    hass = MagicMock()
    hass.data = {}
    async_register_light_services(hass)
    registered = {call.args[1] for call in hass.services.async_register.call_args_list}
    assert registered == {
        "calibrate_strip",
        "swap_light_bars",
        "paint_segments",
        "set_segment_brightness",
        "set_segment_color",
        "set_segment_color_temp",
        "set_installation_direction",
        "read_installation_controls",
        "replace_dreamview_group",
        "delete_dreamview_group",
        "read_dreamview_group",
        "set_dreamview_switch",
        "set_dreamview_member_brightness",
        "set_dreamview_same_brightness",
        "set_dreamview_member_connect",
        "set_dreamview_saturation",
        "set_dreamview_video_settings",
        "set_dreamview_sample",
        "set_dreamview_sound_effects",
    }


def test_segment_service_schema_preserves_integer_strings_only():
    schema = vol.Schema(_SEGMENTS)
    assert schema(["1", "15", 2, "2", "30"]) == [1, 15, 2, 2, 30]
    for invalid in ([], [0], [33], [True], [False], [1.5], [1.0], ["1.5"]):
        with pytest.raises(vol.Invalid):
            schema(invalid)


def test_calibration_service_accepts_one_without_accepting_booleans_or_fractional_values():
    hass = MagicMock(data={})
    async_register_light_services(hass)
    registration = next(
        call for call in hass.services.async_register.call_args_list if call.args[1] == "calibrate_strip"
    )
    schema = registration.args[3]
    target = {"entity_id": "light.strip"}
    assert schema({**target, "length_metres": 1})["length_metres"] == 1
    assert schema({**target, "length_metres": "2", "final_ic_count": 1})["final_ic_count"] == 1
    for key in ("length_metres", "final_ic_count"):
        for value in (True, False, 0, 1.0, 1.5, "1.5"):
            with pytest.raises(vol.Invalid):
                schema({**target, "length_metres": 2, key: value})


def test_paint_scale_schema_accepts_zero_and_one_but_not_boolean_or_fractional_values():
    schema = vol.Schema(_PAINT_SEGMENTS_SCHEMA)
    groups = [{"segments": [1], "rgb_color": [255, 100, 10]}]
    for value in (0, 1, 100, "0", "1"):
        assert schema({"groups": groups, "rgb_scale": value})["rgb_scale"] == int(value)
    for value in (True, False, -1, 101, 0.5, 1.0, "1.5"):
        with pytest.raises(vol.Invalid):
            schema({"groups": groups, "rgb_scale": value})


async def test_setup_entry_adds_light(mock_coordinator):
    entry = MagicMock(runtime_data=mock_coordinator)
    added: list = []
    await async_setup_entry(MagicMock(), entry, lambda entities: added.extend(entities))
    assert len(added) == 1 and isinstance(added[0], GoveeBLELight)


@pytest.mark.parametrize(
    "method,kwargs",
    [
        ("async_paint_segments", {"groups": []}),
        ("async_paint_segments", {"groups": [{"segments": [], "rgb_color": (1, 2, 3)}]}),
        ("async_set_segment_color", {"segments": [], "color": (1, 2, 3)}),
        ("async_set_segment_brightness", {"segments": [], "brightness": 50}),
    ],
)
async def test_segment_services_reject_empty_selections(light, mock_coordinator, method, kwargs):
    with (
        patch.object(light, "_async_supersede_preview", new_callable=AsyncMock) as preview,
        patch("custom_components.ha_govee_led_ble.light_services.async_control_intent") as intent,
        pytest.raises(ServiceValidationError) as exc,
    ):
        await getattr(light, method)(**kwargs)
    assert exc.value.translation_key == "invalid_segments"
    preview.assert_not_awaited()
    intent.assert_not_called()
    mock_coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize("count", [5, 14])
@pytest.mark.parametrize("method", ["async_paint_segments", "async_set_segment_color", "async_set_segment_brightness"])
async def test_segment_service_preflight_uses_effective_profile(light, mock_coordinator, count, method):
    mock_coordinator.profile = replace(mock_coordinator.profile, segment_count=count)
    for index in (count, count + 1, True, 1.5):
        if method == "async_paint_segments":
            kwargs = {
                "groups": [{"segments": [1], "rgb_color": (4, 5, 6)}, {"segments": [index], "rgb_color": (1, 2, 3)}]
            }
        elif method == "async_set_segment_color":
            kwargs = {"segments": [index], "color": (1, 2, 3)}
        else:
            kwargs = {"segments": [index], "brightness": 50}
        if index == count:
            await getattr(light, method)(**kwargs)
            mock_coordinator.async_paint_segments.reset_mock()
            mock_coordinator.async_set_segment_brightness.reset_mock()
            continue
        with (
            patch.object(light, "_async_supersede_preview", new_callable=AsyncMock) as preview,
            patch("custom_components.ha_govee_led_ble.light_services.async_control_intent") as intent,
            pytest.raises(ServiceValidationError) as exc,
        ):
            await getattr(light, method)(**kwargs)
        assert exc.value.translation_key == "invalid_segments"
        preview.assert_not_awaited()
        intent.assert_not_called()
        mock_coordinator.async_paint_segments.assert_not_awaited()
        mock_coordinator.async_set_segment_brightness.assert_not_awaited()
        mock_coordinator.mark_segment_state_optimistic.assert_not_called()
        mock_coordinator.send_command.assert_not_awaited()


async def test_paint_service_serialization_failure_preserves_preview(light, mock_coordinator):
    with (
        patch(
            "custom_components.ha_govee_led_ble.protocol_commands._serialize_xor",
            side_effect=[b"first packet", ValueError("serialization failed")],
        ) as serialize,
        patch.object(light, "_async_supersede_preview", new_callable=AsyncMock) as preview,
        patch("custom_components.ha_govee_led_ble.light_services.async_control_intent") as intent,
        pytest.raises(ServiceValidationError),
    ):
        await light.async_paint_segments(
            [
                {"segments": [1], "rgb_color": (1, 2, 3)},
                {"segments": [2], "rgb_color": (4, 5, 6)},
            ]
        )
    assert serialize.call_count == 2
    preview.assert_not_awaited()
    intent.assert_not_called()
    mock_coordinator.async_paint_segments.assert_not_awaited()
    mock_coordinator.mark_segment_state_optimistic.assert_not_called()
    mock_coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "kwargs", "expected"),
    [
        (
            "async_paint_segments",
            {
                "groups": [
                    {"segments": [1, 2, 3], "rgb_color": (255, 0, 0)},
                    {"segments": [4, 5], "rgb_color": (0, 255, 0)},
                ]
            },
            [((1, 2, 3), (255, 0, 0)), ((4, 5), (0, 255, 0))],
        ),
        (
            "async_paint_segments",
            {
                "groups": [
                    {"segments": [1, 3], "rgb_color": (11, 21, 31)},
                    {"segments": [4], "rgb_color": (99, 9, 1)},
                ],
                "rgb_scale": 50,
            },
            [((1, 3), (6, 11, 16)), ((4,), (50, 5, 1))],
        ),
        (
            "async_set_segment_color",
            {"segments": [2, 4], "color": (10, 20, 30)},
            [((2, 4), (10, 20, 30))],
        ),
    ],
)
async def test_segment_colour_services_normalise_groups(
    light,
    mock_coordinator,
    method,
    kwargs,
    expected,
):
    if method == "async_paint_segments":
        kwargs["groups"] = (
            {"segments": iter(group["segments"]), "rgb_color": group["rgb_color"]} for group in kwargs["groups"]
        )
    else:
        kwargs["segments"] = iter(kwargs["segments"])
    await getattr(light, method)(**kwargs)

    from custom_components.ha_govee_led_ble.coordinator_segments import SegmentPaintRequest

    mock_coordinator.async_paint_segments.assert_awaited_once_with(SegmentPaintRequest(tuple(expected)))


@pytest.mark.parametrize("error", [TypeError("bad segment"), ValueError("bad colour")])
async def test_paint_segments_reports_invalid_input(light, mock_coordinator, error):
    mock_coordinator.async_paint_segments.side_effect = error

    with pytest.raises(ServiceValidationError) as exc:
        await light.async_paint_segments([{"segments": [1], "rgb_color": (1, 2, 3)}])

    assert exc.value.translation_key == "invalid_segments"


async def test_invalid_paint_scale_does_not_supersede_preview(light, mock_coordinator, monkeypatch):
    supersede = AsyncMock()
    monkeypatch.setattr(light, "_async_supersede_preview", supersede)
    with pytest.raises(ServiceValidationError):
        await light.async_paint_segments([{"segments": [1], "rgb_color": (1, 2, 3)}], rgb_scale=True)
    supersede.assert_not_awaited()
    mock_coordinator.async_paint_segments.assert_not_awaited()


@pytest.mark.parametrize("error_type", [BleakError, GoveeCryptoError, GoveeTransportError])
@pytest.mark.parametrize("operation", ["paint", "brightness"])
async def test_segment_service_wraps_device_failure(light, mock_coordinator, error_type, operation):
    writer = (
        mock_coordinator.async_paint_segments if operation == "paint" else mock_coordinator.async_set_segment_brightness
    )
    writer.side_effect = error_type("device failed")
    with pytest.raises(HomeAssistantError) as exc:
        if operation == "paint":
            await light.async_paint_segments([{"segments": [1], "rgb_color": (1, 2, 3)}])
        else:
            await light.async_set_segment_brightness([1], 42)
    assert not isinstance(exc.value, ServiceValidationError)
    assert exc.value.translation_key == "device_command_failed"
    writer.assert_awaited_once()


async def test_set_segment_brightness_sends_packet(light, mock_coordinator):
    light.async_write_ha_state = MagicMock()
    await light.async_set_segment_brightness(segments=iter([2, 4]), brightness=60)
    mock_coordinator.async_set_segment_brightness.assert_awaited_once_with([2, 4], 60)
    light.async_write_ha_state.assert_called_once_with()


async def test_selector_cache_reuses_entries_and_invalidates_across_all_inputs(
    hass, mock_h6199_coordinator, monkeypatch
):
    from custom_components.ha_govee_led_ble.video_applicability import validate_video_request
    from tests.test_h6199_capabilities import set_qualified_identity

    set_qualified_identity(mock_h6199_coordinator)
    backend = await EffectBackend.async_create(hass)
    await backend.template_defaults.async_set(
        CatalogueTemplateDefault(
            config_entry_id="entry-a",
            model="H6199",
            template_id="template:video:movie",
            updated_at="2026-08-27T00:00:00Z",
            content=VideoProfile("H6199", "movie", True, 70, False, 50, 10, None, None),
        )
    )
    entity = GoveeBLELight(mock_h6199_coordinator, config_entry_id="entry-a", effect_backend=backend)
    entity.hass = hass
    entity.async_write_ha_state = MagicMock()
    mock_h6199_coordinator.is_on = True
    mock_h6199_coordinator.effect = None
    mock_h6199_coordinator.scene_code = None
    mock_h6199_coordinator.effect_categories = frozenset({"video", "effects"})
    mock_h6199_coordinator.color_mode = ParsedMode.VIDEO
    mock_h6199_coordinator.video_mode = "movie"

    with (
        patch(
            "custom_components.ha_govee_led_ble.light.effect_selector_entries",
            wraps=effect_selector_entries,
        ) as build_selector,
        patch.object(
            CatalogueTemplateDefault,
            "from_dict",
            wraps=CatalogueTemplateDefault.from_dict,
        ) as parse_template,
        patch(
            "custom_components.ha_govee_led_ble.light.validate_video_request", wraps=validate_video_request
        ) as validate_available,
    ):
        for _ in range(4):
            _ = entity.supported_features
            _ = entity.capability_attributes
            _ = entity.state_attributes
            assert entity.effect == "Movie"
        assert build_selector.call_count == 1
        assert parse_template.call_count == 1
        assert validate_available.call_count == 1

        workspace = ActiveEffectWorkspace(
            config_entry_id="entry-a",
            model="H6199",
            selector_label="Unsaved",
            content=VideoProfile("H6199", "movie", True, 80, False, 50, None, None, None),
            origin=Origin(),
            observable_signature="video:movie",
            updated_at="2026-08-27T00:01:00Z",
            generation=1,
        )
        backend.active_workspaces.set(workspace)
        assert entity.effect_list[:2] == ["off", "Custom"]
        assert build_selector.call_count == 2
        for _ in range(3):
            assert entity._selector_entries(active_custom=False)
            assert entity._selector_entries(active_custom=True)
        assert build_selector.call_count == 2
        assert validate_available.call_count == 2
        backend.active_workspaces.clear("entry-a")

        family = MODEL_EFFECT_CATALOGUES["H6199"].effects[0]
        saved = LibraryItem.new(
            "Custom Pulse",
            PaletteDiyEffect("H6199", family.family, family.variations[0].variant, 50, ((255, 0, 0), (0, 255, 0))),
        )
        snapshot = await backend.library.async_create(saved)
        entity._library_updated(snapshot)
        assert "Custom Pulse" in entity.effect_list
        assert build_selector.call_count == 3

        mock_h6199_coordinator.prefix_effect_names = True
        assert any(label.startswith("Video: ") for label in entity.effect_list)
        assert build_selector.call_count == 4

        mock_h6199_coordinator.effect_categories = frozenset({"video"})
        mock_h6199_coordinator.always_include_custom_effects = False
        assert "Custom Pulse" not in entity.effect_list
        mock_h6199_coordinator.always_include_custom_effects = True
        assert "Effect: Custom Pulse" in entity.effect_list
        assert build_selector.call_count == 6

        mock_h6199_coordinator.fw_version = "1.07.02"
        assert "Video: Movie" not in entity.effect_list
        assert "Video: Game" in entity.effect_list
        assert build_selector.call_count == 7

        set_qualified_identity(mock_h6199_coordinator)
        assert "Video: Movie" in entity.effect_list
        mock_h6199_coordinator.camera_status = "absent"
        assert "Video: Game" not in entity.effect_list
        mock_h6199_coordinator.camera_status = "normal"
        assert "Video: Movie" in entity.effect_list
        assert build_selector.call_count == 8

        mock_h6199_coordinator.effect_families = frozenset({"scenes"})
        assert "Video: Movie" not in entity.effect_list
        mock_h6199_coordinator.effect_families = frozenset({"video", "scenes"})
        assert "Video: Movie" in entity.effect_list
        assert build_selector.call_count >= 9

        before_scene = build_selector.call_count
        mock_h6199_coordinator.effect_categories = frozenset({"video", "scenes", "effects"})
        assert entity.effect_list
        after_categories = build_selector.call_count
        assert after_categories == before_scene + 1
        synthetic_scene = next(iter(MODEL_SCENES["H6199"].values()))
        monkeypatch.setitem(MODEL_SCENES["H6199"], "synthetic_test_scene", synthetic_scene)
        monkeypatch.setitem(MODEL_SCENE_LABELS["H6199"], "synthetic_test_scene", "Synthetic Test Scene")
        assert "Scene: Synthetic Test Scene" in entity.effect_list
        assert build_selector.call_count == after_categories + 1

        mock_h6199_coordinator.profile = replace(mock_h6199_coordinator.profile, video_modes=("movie",))
        assert "Video: Game" not in entity.effect_list
        assert build_selector.call_count == after_categories + 2

        catalogue = MODEL_EFFECT_CATALOGUES["H6199"]
        monkeypatch.setitem(MODEL_EFFECT_CATALOGUES, "H6199", replace(catalogue, palette_min=3))
        assert "Effect: Custom Pulse" not in entity.effect_list
        monkeypatch.setitem(MODEL_EFFECT_CATALOGUES, "H6199", catalogue)
        assert "Effect: Custom Pulse" in entity.effect_list

        from custom_components.ha_govee_led_ble import effect_contracts
        from custom_components.ha_govee_led_ble.effect_contracts import ApplicationRoute, CapabilityWorkflow

        monkeypatch.setattr(
            effect_contracts,
            "RELEASE_CAPABILITY_CONTRACT",
            tuple(
                replace(cap, application_route=ApplicationRoute.NONE)
                if cap.model == "H6199" and cap.workflow is CapabilityWorkflow.PALETTE_DIY
                else cap
                for cap in effect_contracts.RELEASE_CAPABILITY_CONTRACT
            ),
        )
        assert "Effect: Custom Pulse" not in entity.effect_list

        mock_h6199_coordinator.fw_version = "1.07.02"
        assert "Video: Movie" not in entity.effect_list
        before_default = build_selector.call_count
        stored = backend.template_defaults.get("entry-a", "template:video:movie")
        assert stored is not None
        await backend.template_defaults.async_set(
            replace(
                stored,
                content=VideoProfile("H6199", "movie", True, 70, False, 50, None, None, None),
                content_hash="",
            )
        )
        assert "Video: Movie" in entity.effect_list
        assert build_selector.call_count == before_default + 1


async def test_segment_services_reject_unsupported(mock_coordinator):
    mock_coordinator.profile = replace(MODEL_PROFILES["H617A"], segment_count=0)
    e = GoveeBLELight(mock_coordinator)
    e.async_write_ha_state = MagicMock()
    actions = (
        lambda: e.async_paint_segments([{"segments": [1], "rgb_color": (1, 2, 3)}]),
        lambda: e.async_set_segment_color(segments=[1], color=(1, 2, 3)),
        lambda: e.async_set_segment_brightness(segments=[1], brightness=50),
    )
    for action in actions:
        with pytest.raises(ServiceValidationError) as exc:
            await action()
        assert exc.value.translation_key == "unsupported_model"
        assert exc.value.translation_placeholders is not None
        assert exc.value.translation_placeholders["model"] == "H617A"
    mock_coordinator.async_paint_segments.assert_not_awaited()
    mock_coordinator.send_command.assert_not_called()


@pytest.mark.parametrize("allowed", [False, True])
async def test_swap_light_bars_service_follows_semantic_capability(mock_coordinator, monkeypatch, allowed: bool):
    mock_coordinator.profile = ModelProfile(
        "Synthetic bar profile",
        command_grammar="H6046",
        command_ack_grammar="H6046",
        command_operations=frozenset({"swap_bars"} if allowed else {"power"}),
        status_grammar="H6046",
        setting_grammar="H6046",
        boolean_controls=frozenset({"left_bar_enabled", "right_bar_enabled"}),
    )
    entity = GoveeBLELight(mock_coordinator)
    write_state = MagicMock()
    supersede = AsyncMock()
    swap = AsyncMock()
    monkeypatch.setattr(entity, "async_write_ha_state", write_state)
    monkeypatch.setattr(entity, "_async_supersede_preview", supersede)
    monkeypatch.setattr(mock_coordinator, "async_swap_bars", swap)

    if not allowed:
        with pytest.raises(ServiceValidationError) as raised:
            await entity.async_swap_light_bars()
        assert raised.value.translation_key == "unsupported_model"
        supersede.assert_not_awaited()
        swap.assert_not_awaited()
        write_state.assert_not_called()
        return

    await entity.async_swap_light_bars()
    supersede.assert_awaited_once_with()
    swap.assert_awaited_once_with()
    write_state.assert_called_once()


def test_segment_colors_attribute_present(light, mock_coordinator):
    mock_coordinator.segment_colors = [(10, 20, 30)] * 15
    assert light.extra_state_attributes == {
        "segment_colors": [[10, 20, 30]] * 15,
        "segment_brightness": [100] * 15,
        "segment_state_source": "initial",
    }


def test_h6199_segment_surface_is_exposed(h6199_light):
    assert h6199_light.extra_state_attributes == {
        "segment_colors": [[255, 255, 255]] * 15,
        "segment_brightness": [100] * 15,
        "segment_state_source": "initial",
    }


async def test_whole_strip_write_fills_segment_colors(light, mock_coordinator):
    mock_coordinator.segment_colors = [(1, 2, 3)] * 15
    await light.async_turn_on(rgb_color=(10, 20, 30))
    assert mock_coordinator.segment_colors == [(10, 20, 30)] * 15
    await light.async_turn_on(color_temp_kelvin=4000)
    assert mock_coordinator.segment_colors == [table_kelvin_rgb(4000)] * 15


def test_segment_colors_attribute_absent_for_zero_count(mock_coordinator):
    mock_coordinator.profile = replace(MODEL_PROFILES["H617A"], segment_count=0)
    mock_coordinator.segment_colors = []
    attrs = GoveeBLELight(mock_coordinator).extra_state_attributes
    assert "segment_colors" not in attrs
    assert attrs == {}


@pytest.mark.parametrize(
    (
        "segment_count",
        "initial_colors",
        "initial_source",
        "stored_colors",
        "stored_brightness",
        "expected_colors",
        "expected_brightness",
        "reads_last_state",
        "updates_coordinator",
    ),
    [
        pytest.param(
            15,
            [(255, 255, 255)] * 15,
            "initial",
            [[1, 2, 3]] * 15,
            [40] * 15,
            [(1, 2, 3)] * 15,
            [40] * 15,
            True,
            True,
            id="restores-last-state",
        ),
        pytest.param(
            15,
            [(255, 255, 255)] * 15,
            "observed",
            [[1, 2, 3]] * 15,
            [40] * 15,
            [(255, 255, 255)] * 15,
            [100] * 15,
            False,
            False,
            id="observed-white-device-state",
        ),
        pytest.param(
            15,
            [(255, 255, 255)] * 15,
            "initial",
            [[1, 2, 3]] * 15,
            None,
            [(255, 255, 255)] * 15,
            [100] * 15,
            True,
            False,
            id="missing-brightness",
        ),
        pytest.param(
            15,
            [(255, 255, 255)] * 15,
            "initial",
            [[1, 2]] * 15,
            [40] * 15,
            [(255, 255, 255)] * 15,
            [100] * 15,
            True,
            False,
            id="malformed-last-state",
        ),
        pytest.param(0, [], "initial", [[1, 2, 3]], [40], [], [], False, False, id="unsupported-model"),
    ],
)
async def test_segment_restore(
    light,
    mock_coordinator,
    segment_count,
    initial_colors,
    initial_source,
    stored_colors,
    stored_brightness,
    expected_colors,
    expected_brightness,
    reads_last_state,
    updates_coordinator,
):
    mock_coordinator.profile = replace(MODEL_PROFILES["H617A"], segment_count=segment_count)
    mock_coordinator.segment_colors = initial_colors
    mock_coordinator.segment_brightness = [100] * segment_count
    mock_coordinator.segment_state_source = initial_source
    last_state = MagicMock(
        attributes={
            "segment_colors": stored_colors,
            "segment_brightness": stored_brightness,
        }
    )
    light.async_get_last_state = AsyncMock(return_value=last_state)

    await light._async_restore_segments()

    assert mock_coordinator.segment_colors == expected_colors
    assert mock_coordinator.segment_brightness == expected_brightness
    assert mock_coordinator.segment_state_source == ("restored" if updates_coordinator else initial_source)
    if reads_last_state:
        light.async_get_last_state.assert_awaited_once()
    else:
        light.async_get_last_state.assert_not_awaited()
    if updates_coordinator:
        mock_coordinator.async_set_updated_data.assert_called_once_with(mock_coordinator.data)
    else:
        mock_coordinator.async_set_updated_data.assert_not_called()


def test_coerce_segment_colors_variants():
    assert _coerce_segment_colors([[1, 2, 3], [4, 5, 6]], 2) == [(1, 2, 3), (4, 5, 6)]
    assert _coerce_segment_colors([[300, -5, 10]], 1) == [(255, 0, 10)]
    assert _coerce_segment_colors([(7, 8, 9)], 1) == [(7, 8, 9)]
    assert _coerce_segment_colors("nope", 1) is None
    assert _coerce_segment_colors([[1, 2, 3]], 2) is None
    assert _coerce_segment_colors([[1, 2]], 1) is None
    assert _coerce_segment_colors([["a", "b", "c"]], 1) is None
    assert _coerce_segment_brightness([0, 50, 100], 3) == [0, 50, 100]
    assert _coerce_segment_brightness([-1, 101], 2) == [0, 100]
    assert _coerce_segment_brightness([True], 1) is None


async def test_async_added_to_hass_triggers_restore(light):
    light._async_restore_static_color = AsyncMock()
    light._async_restore_segments = AsyncMock()
    with patch(
        "custom_components.ha_govee_led_ble.entity.GoveeBLEEntity.async_added_to_hass",
        new_callable=AsyncMock,
    ) as super_added:
        await light.async_added_to_hass()
    super_added.assert_awaited_once()
    light._async_restore_static_color.assert_awaited_once()
    light._async_restore_segments.assert_awaited_once()


async def test_restore_static_rgb_as_last_known_presentation(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.COLOUR
    light.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={
                "effect": "off",
                "color_mode": ColorMode.RGB,
                "rgb_color": [12, 34, 56],
                "segment_colors": [[12, 34, 56]] * 15,
                "segment_brightness": [100] * 15,
            }
        )
    )

    await light._async_restore_static_color()
    await light._async_restore_segments()

    assert mock_coordinator.rgb_color == (12, 34, 56)
    assert mock_coordinator.segment_colors == [(12, 34, 56)] * 15
    assert light._attr_color_mode is ColorMode.RGB
    mock_coordinator.send_command.assert_not_awaited()


async def test_restore_static_colour_temperature_as_last_known_presentation(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.COLOUR
    light.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={
                "color_mode": ColorMode.COLOR_TEMP,
                "color_temp_kelvin": 4200,
            }
        )
    )

    await light._async_restore_static_color()

    assert mock_coordinator.color_temp_kelvin == 4200
    assert light._attr_color_mode is ColorMode.COLOR_TEMP
    mock_coordinator.send_command.assert_not_awaited()


@pytest.mark.parametrize(
    ("color_mode", "rgb_color", "color_temp_kelvin"),
    [
        (ColorMode.RGB, (12, 34, 56), None),
        (ColorMode.COLOR_TEMP, (255, 255, 255), 4200),
    ],
)
async def test_h6076_restores_static_colour_after_off_state_restart(
    mock_h6076_coordinator,
    color_mode,
    rgb_color,
    color_temp_kelvin,
):
    previous = GoveeBLELight(mock_h6076_coordinator)
    previous._attr_color_mode = color_mode
    mock_h6076_coordinator.rgb_color = rgb_color
    mock_h6076_coordinator.color_temp_kelvin = color_temp_kelvin
    stored = previous.extra_restore_state_data

    assert stored is not None
    stored_dict = stored.as_dict()
    assert stored_dict["color_mode"] == color_mode.value
    assert stored_dict["rgb_color"] == (list(rgb_color) if color_mode is ColorMode.RGB else None)
    assert stored_dict["color_temp_kelvin"] == color_temp_kelvin

    mock_h6076_coordinator.rgb_color = (255, 255, 255)
    mock_h6076_coordinator.color_temp_kelvin = None
    restored = GoveeBLELight(mock_h6076_coordinator)
    restored.async_write_ha_state = MagicMock()
    restored.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={
                "color_mode": None,
                "rgb_color": None,
                "color_temp_kelvin": None,
            }
        )
    )
    restored.async_get_last_extra_data = AsyncMock(return_value=RestoredExtraData(stored_dict))

    await restored._async_restore_static_color()

    assert restored._attr_color_mode is color_mode
    assert mock_h6076_coordinator.rgb_color == rgb_color
    assert mock_h6076_coordinator.color_temp_kelvin == color_temp_kelvin
    mock_h6076_coordinator.send_command.assert_not_awaited()
    mock_h6076_coordinator.async_set_updated_data.assert_called_once_with(mock_h6076_coordinator.data)

    await restored.async_turn_on()

    assert [call.args[0] for call in mock_h6076_coordinator.send_command.await_args_list] == [
        build_power(True, "H6076")
    ]
    state_attributes = restored.state_attributes
    assert state_attributes is not None
    assert state_attributes["color_mode"] is color_mode
    if color_mode is ColorMode.RGB:
        assert state_attributes["rgb_color"] == rgb_color
    assert state_attributes["color_temp_kelvin"] == color_temp_kelvin


async def test_restore_ignores_state_saved_during_an_effect(light, mock_coordinator):
    mock_coordinator.rgb_color = (1, 2, 3)
    light.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={"color_mode": "brightness", "effect": "Rainbow", "rgb_color": None, "color_temp_kelvin": None}
        )
    )
    light.async_get_last_extra_data = AsyncMock(return_value=None)

    await light._async_restore_static_color()

    assert mock_coordinator.rgb_color == (1, 2, 3)
    mock_coordinator.async_set_updated_data.assert_not_called()


async def test_restore_static_colour_ignores_malformed_extra_data(light, mock_coordinator):
    light.async_get_last_state = AsyncMock(return_value=SimpleNamespace(attributes={"color_mode": None}))
    light.async_get_last_extra_data = AsyncMock(
        return_value=RestoredExtraData(
            {
                "color_mode": ColorMode.COLOR_TEMP.value,
                "color_temp_kelvin": "invalid",
            }
        )
    )

    await light._async_restore_static_color()

    assert light.color_mode is ColorMode.RGB
    assert mock_coordinator.color_temp_kelvin is None
    mock_coordinator.async_set_updated_data.assert_not_called()


async def test_restore_static_state_never_replaces_observed_segments(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.COLOUR
    mock_coordinator.segment_state_source = "observed"
    mock_coordinator.segment_colors = [(255, 255, 255)] * 15
    mock_coordinator.rgb_color = (255, 255, 255)
    light.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={
                "color_mode": ColorMode.RGB,
                "rgb_color": [12, 34, 56],
                "segment_colors": [[12, 34, 56]] * 15,
                "segment_brightness": [50] * 15,
            }
        )
    )

    await light._async_restore_static_color()
    await light._async_restore_segments()

    assert mock_coordinator.rgb_color == (255, 255, 255)
    assert mock_coordinator.segment_colors == [(255, 255, 255)] * 15
    assert mock_coordinator.segment_brightness == [100] * 15
    assert mock_coordinator.segment_state_source == "observed"
    mock_coordinator.mark_segment_state_restored.assert_not_called()


async def test_restore_kelvin_only_when_observed_companion_matches(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.COLOUR
    mock_coordinator.segment_state_source = "observed"
    mock_coordinator.segment_colors = [table_kelvin_rgb(4200)] * 15
    light.async_get_last_state = AsyncMock(
        return_value=SimpleNamespace(
            attributes={
                "color_mode": ColorMode.COLOR_TEMP,
                "color_temp_kelvin": 4200,
            }
        )
    )

    await light._async_restore_static_color()

    assert mock_coordinator.color_temp_kelvin == 4200
    assert mock_coordinator.segment_state_source == "observed"


async def test_restore_static_colour_never_overwrites_a_live_effect(light, mock_coordinator):
    mock_coordinator.color_mode = ParsedMode.SCENE
    mock_coordinator.effect = "rainbow"
    light.async_get_last_state = AsyncMock()

    await light._async_restore_static_color()

    light.async_get_last_state.assert_not_called()
    assert mock_coordinator.effect == "rainbow"


async def test_control_lock_keeps_failed_rollback_before_newer_colour(light, mock_coordinator):
    mock_coordinator.is_on = True
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    sent: list[bytes] = []
    red = build_color_rgb(255, 0, 0)
    blue = build_color_rgb(0, 0, 255)

    async def transmit(_uuid, packet: bytes, *, response) -> None:
        sent.append(packet)
        if packet == red:
            first_started.set()
            await release_first.wait()
            raise BleakError("failed red write")

    mock_coordinator._client.write_gatt_char.side_effect = transmit
    first = asyncio.create_task(light.async_turn_on(rgb_color=(255, 0, 0)))
    try:
        await asyncio.wait_for(first_started.wait(), timeout=1)
    except TimeoutError:
        if first.done():
            await first
        raise
    second = asyncio.create_task(light.async_turn_on(rgb_color=(0, 0, 255)))
    await asyncio.sleep(0)
    assert sent == [red]

    release_first.set()
    with pytest.raises(HomeAssistantError) as exc:
        await first
    assert exc.value.translation_key == "partial_command"
    await second

    assert sent == [red, blue]
    assert mock_coordinator.rgb_color == (0, 0, 255)


async def test_failed_rgb_keeps_unset_music_style_for_native_bloom(hass, monkeypatch):
    bloom = music_variant(MODEL_PROFILES["H617A"], 0x30)
    assert bloom is not None
    profile = ModelProfile(
        "Synthetic Bloom default",
        command_grammar="H617A",
        supports_rgb=True,
        whole_device_mask_override=0x7FFF,
        music_modes=("bloom",),
        music_variants=(replace(bloom, calm_default=True),),
    )
    monkeypatch.setitem(MODEL_PROFILES, "TEST-BLOOM-ROLLBACK", profile)
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "TEST-BLOOM-ROLLBACK", configuration_url=None)
    coord.is_on = True
    assert coord._music_calm is None
    coord.send_command = AsyncMock(side_effect=RuntimeError("failed RGB"))
    with pytest.raises(HomeAssistantError):
        await GoveeBLELight(coord).async_turn_on(rgb_color=(1, 2, 3))
    assert coord._music_calm is None
    coord.send_command = AsyncMock()
    from tests.test_music_commands import _music_transport

    with _music_transport(coord) as physical:
        await coord.async_select_music_slug("bloom")
        assert [call.args[1] for call in physical.await_args_list] == list(
            prepare_music_request(coord.model, "bloom", 99, None, True, {})
        )
    coord.send_command.assert_not_awaited()


async def test_failed_rgb_preserves_newer_observed_music_style(hass):
    coord = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H617A", configuration_url=None)
    coord.is_on = True
    assert coord._music_calm is None

    async def send(_packet, **_kwargs):
        coord._notify_callback(None, bytearray.fromhex("aa051303580100000000000000000000000000e6"))
        raise RuntimeError("failed RGB after music notification")

    coord.send_command = AsyncMock(side_effect=send)
    with pytest.raises(HomeAssistantError):
        await GoveeBLELight(coord).async_turn_on(rgb_color=(1, 2, 3))
    assert coord.active_mode == "music" and coord.music_mode == "rhythm"
    assert coord._music_calm is True and coord.music_sensitivity == 88


@pytest.mark.parametrize(("stored", "expected"), [(3123, 3100), (3150, 3200), (500, 1000), (12000, 10000)])
def test_restored_kelvin_is_quantised_to_the_table_grid(stored: int, expected: int) -> None:
    restored = _coerce_static_color({"color_mode": "color_temp", "color_temp_kelvin": stored}, MODEL_PROFILES["H617A"])
    assert restored is not None and restored.color_temp_kelvin == expected


@pytest.mark.parametrize(("source", "expected"), [("restored", 2000), ("observed", 1500)])
def test_kelvin_presentation_preserves_observations_but_bounds_restoration(light, mock_coordinator, source, expected):
    mock_coordinator.color_temp_kelvin = 1500
    light._attr_color_mode = ColorMode.COLOR_TEMP
    mock_coordinator.color_mode = None
    mock_coordinator.color_temp_kelvin_source = source
    assert light.color_temp_kelvin == expected


async def test_queued_light_requests_merge_into_the_newest_state(light):
    release = asyncio.Event()
    sent: list[object] = []

    async def turn_on(**kwargs):
        sent.append(kwargs)
        if len(sent) == 1:
            await release.wait()

    async def turn_off():
        sent.append("off")

    light._async_handle_turn_on = turn_on
    light._async_handle_turn_off = turn_off
    first = asyncio.create_task(light.async_turn_on(brightness=10))
    await asyncio.sleep(0)
    queued = [
        asyncio.create_task(light.async_turn_on(brightness=20, color_temp_kelvin=3000)),
        asyncio.create_task(light.async_turn_off()),
        asyncio.create_task(light.async_turn_on(brightness=30, color_temp_kelvin=4000)),
        asyncio.create_task(light.async_turn_on(rgb_color=(1, 2, 3))),
    ]
    await asyncio.sleep(0)
    release.set()
    await asyncio.gather(first, *queued)

    assert sent == [{"brightness": 10}, {"brightness": 30, "rgb_color": (1, 2, 3)}]
