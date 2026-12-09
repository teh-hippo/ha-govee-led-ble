"""Light entity for HA Govee LED BLE."""

# fmt: off
import asyncio
import logging
import os
import traceback
from collections.abc import Awaitable, Callable, Generator, Mapping
from contextlib import AsyncExitStack, contextmanager, nullcontext
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    COLOR_MODES_BRIGHTNESS,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import EntityPlatformState
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity
from homeassistant.util import dt as dt_util
from homeassistant.util.color import brightness_to_value

from . import effect_contracts
from .const import (
    DOMAIN,
    EFFECT_CATEGORIES,
    EFFECT_CATEGORY_REACTIVE,
    EFFECT_CATEGORY_SCENES,
    EFFECT_CATEGORY_VIDEO,
    EFFECT_FAMILY_MUSIC,
    EFFECT_FAMILY_SCENES,
    EFFECT_FAMILY_VIDEO,
    MODEL_PROFILES,
    ModelProfile,
    ReadDomain,
    get_profile,
    light_unique_id,
    resolve_model,
    supported_effect_categories,
)
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator import GoveeBLECoordinator
from .coordinator_base import async_prepare_effect_profile, require_scene_command_identity
from .coordinator_control import ControlStateSnapshot, ControlWriteRequest
from .coordinator_modes import ModeTransitionPurpose
from .coordinator_refresh import RefreshRequest
from .coordinator_sources import (
    PreparedSourceColour,
    SourceTurnOnRequest,
    main_source_colour,
    main_source_colours,
    prepare_source_colour,
)
from .coordinator_status import ParsedMode
from .effect_backend import EffectBackend
from .effect_catalogue import MODEL_EFFECT_CATALOGUES
from .effect_compiler import (
    CompiledMusicProfile,
    CompiledStaticRgb,
    CompiledVideoProfile,
    bind_compiled_geometry,
    compile_application,
    configured_scene_geometry_authority,
    require_scene_geometry_authority,
    resolve_diy_code,
    validate_compiled_geometry,
)
from .effect_contracts import CapabilityWorkflow, require_effect_route
from .effect_deployments import DeploymentRecord
from .effect_diagnostics import DiagnosticOutcome, DiagnosticStage
from .effect_domain import BuiltinScene, CatalogueRef, EffectValidationError, LibraryItem, effect_content_workflow
from .effect_runtime import (
    active_workspace_matches,
    async_apply_compiled_profile,
    async_preflight_compiled_profile,
    observable_signatures_for_coordinator,
)
from .effect_scenes import scene_default_for
from .effect_selector import (
    EffectSelectorEntry,
    compatible_saved_effects,
    effect_selector_entries,
    normalise_effect_name,
    resolve_effect_selector,
    saved_effect_visible,
)
from .effect_setup import get_effect_backend
from .effect_storage import (
    EffectNotFoundError,
    EffectVersionConflictError,
    LibrarySnapshot,
)
from .entity import GoveeBLEEntity
from .generated_protocol_adapter import build_brightness, build_power, require_profile_packet
from .light_commands import build_color_rgb, build_color_temp, kelvin_rendering_matches, normalize_kelvin
from .light_services import (
    _GoveeLightServicesMixin,
)
from .light_source import GoveeBLESourceLight
from .music_commands import prepare_music_request
from .music_protocol import music_code_for
from .music_semantics import music_variant
from .native_profile_controls import ResidentVideoSelection, async_prepare_video_mode, async_require_video_controls
from .native_profile_controls import apply_active_video_mode as apply_active_video_mode
from .native_scenes import build_native_scene_packets, native_scene_uses_geometry
from .palette_scene_decoder import decode_palette_scene
from .scenes import (
    MODEL_SCENE_ALIASES,
    MODEL_SCENE_LABELS,
    MODEL_SCENES,
    resolve_scene_target,
    scene_for_profile,
)
from .video_applicability import (
    CameraUnavailableError,
    requested_video_controls,
    require_video_controls,
    require_video_mode,
    validate_video_request,
    video_identity_fields,
    video_mode_controls,
)

# fmt: on

PARALLEL_UPDATES = 0
_LIGHT_MODE_ATTRS = frozenset({ATTR_RGB_COLOR, ATTR_COLOR_TEMP_KELVIN, ATTR_EFFECT})

_LOGGER = logging.getLogger(__name__)
_PACKAGE_DIR = f"{Path(__file__).parent}{os.sep}"


def _failure_origin(error: BaseException) -> str:
    """Describe an exception chain by type, trusted translation key and raise site, never by message."""
    parts: list[str] = []
    current: BaseException | None = error
    while current is not None and len(parts) < 4:
        part = type(current).__name__
        if isinstance(current, HomeAssistantError) and current.translation_key:
            part += f"[{current.translation_key}]"
        if frames := traceback.extract_tb(current.__traceback__):
            # The innermost integration frame says which operation failed; library frames rarely do.
            frame = next((frame for frame in reversed(frames) if frame.filename.startswith(_PACKAGE_DIR)), frames[-1])
            part += f" at {Path(frame.filename).name}:{frame.lineno}"
        parts.append(part)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return " <- ".join(parts)


@dataclass(frozen=True, slots=True)
class _SelectorCacheEntry:
    references: tuple[object, ...]
    context: tuple[object, ...]
    catalogues: tuple[Mapping[str, object], ...]
    entries: tuple[EffectSelectorEntry, ...]

    def matches(
        self,
        references: tuple[object, ...],
        context: tuple[object, ...],
        catalogues: tuple[Mapping[str, object], ...],
    ) -> bool:
        return (
            all(left is right for left, right in zip(self.references, references, strict=True))
            and self.context == context
            and self.catalogues == catalogues
        )


@dataclass(frozen=True, slots=True)
class _StaticColorRestoreData(ExtraStoredData):
    color_mode: ColorMode
    rgb_color: tuple[int, int, int] | None = None
    color_temp_kelvin: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            ATTR_COLOR_MODE: self.color_mode.value,
            ATTR_RGB_COLOR: list(self.rgb_color) if self.rgb_color is not None else None,
            ATTR_COLOR_TEMP_KELVIN: self.color_temp_kelvin,
        }


def _coerce_rgb(raw: Any) -> tuple[int, int, int] | None:
    if not isinstance(raw, list | tuple) or len(raw) != 3:
        return None
    try:
        red, green, blue = (int(channel) for channel in raw)
    except TypeError, ValueError:
        return None
    return (
        max(0, min(255, red)),
        max(0, min(255, green)),
        max(0, min(255, blue)),
    )


def _coerce_static_color(
    attributes: Mapping[str, Any],
    profile: ModelProfile,
) -> _StaticColorRestoreData | None:
    raw_mode = attributes.get(ATTR_COLOR_MODE)
    if isinstance(raw_mode, ColorMode):
        restored_mode = raw_mode
    elif isinstance(raw_mode, str):
        try:
            restored_mode = ColorMode(raw_mode)
        except ValueError:
            return None
    else:
        return None
    if restored_mode is ColorMode.RGB:
        if not profile.supports_rgb or (restored_rgb := _coerce_rgb(attributes.get(ATTR_RGB_COLOR))) is None:
            return None
        return _StaticColorRestoreData(restored_mode, rgb_color=restored_rgb)
    if restored_mode is not ColorMode.COLOR_TEMP or not profile.supports_color_temperature:
        return None
    try:
        restored_kelvin = int(attributes[ATTR_COLOR_TEMP_KELVIN])
    except KeyError, TypeError, ValueError:
        return None
    return _StaticColorRestoreData(
        restored_mode,
        # Identity may still be unresolved, so only the shared table bounds it; presentation clamps to the device range.
        color_temp_kelvin=normalize_kelvin(restored_kelvin),
    )


def _coerce_segment_colors(raw: Any, count: int) -> list[tuple[int, int, int]] | None:
    """Validate a restored ``segment_colors`` attribute into RGB tuples, or None if malformed."""
    if not isinstance(raw, list) or len(raw) != count:
        return None
    colors: list[tuple[int, int, int]] = []
    for item in raw:
        if not isinstance(item, list | tuple) or len(item) != 3:
            return None
        try:
            r, g, b = int(item[0]), int(item[1]), int(item[2])
        except TypeError, ValueError:
            return None
        colors.append((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))
    return colors


def _coerce_segment_brightness(raw: Any, count: int) -> list[int] | None:
    if not isinstance(raw, list | tuple) or len(raw) != count:
        return None
    values: list[int] = []
    for value in raw:
        if not isinstance(value, int) or isinstance(value, bool):
            return None
        values.append(max(0, min(100, value)))
    return values


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = config_entry.runtime_data
    main_light = GoveeBLELight(
        coordinator,
        config_entry_id=config_entry.entry_id,
        effect_backend=get_effect_backend(hass),
    )
    async_add_entities([main_light])
    added: set[str] = set()

    def add_sources() -> None:
        sources = [
            source for source in coordinator.native_presentation_profile.light_sources if source.key not in added
        ]
        if sources:
            added.update(source.key for source in sources)
            async_add_entities([GoveeBLESourceLight(coordinator, source.key, main_light) for source in sources])

    add_sources()
    config_entry.async_on_unload(coordinator.async_add_listener(add_sources))


class GoveeBLELight(_GoveeLightServicesMixin, GoveeBLEEntity, RestoreEntity, LightEntity):
    _attr_name = None
    _pending_turn_on: dict[str, Any] | None = None

    def __init__(
        self,
        coordinator: GoveeBLECoordinator,
        *,
        config_entry_id: str | None = None,
        effect_backend: EffectBackend | None = None,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = light_unique_id(coordinator.address)
        self._attr_device_info = coordinator.device_info
        self._config_entry_id = config_entry_id
        self._effect_backend = effect_backend
        self._library_snapshot = (
            effect_backend.application.library_snapshot() if effect_backend is not None else LibrarySnapshot(())
        )
        self._selector_cache: tuple[_SelectorCacheEntry, ...] = ()

    @contextmanager
    def _rollback(self) -> Generator[Callable[[], None]]:
        modes: list[tuple[ControlStateSnapshot, ColorMode | None]] = []
        try:
            with self.coordinator.control_state_checkpoint() as transaction:
                modes.append((transaction.current, self._attr_color_mode))

                def checkpoint() -> None:
                    modes.append((transaction.checkpoint(), self._attr_color_mode))

                yield checkpoint
        except Exception as err:
            for snapshot, mode in reversed(modes):
                if not transaction.mode_observed(snapshot):
                    self._attr_color_mode = mode
            _LOGGER.debug("Light command failed model=%s failure=%s", self.coordinator.model, _failure_origin(err))
            if isinstance(err, HomeAssistantError):
                raise
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=f"camera_{err.state}"
                if isinstance(err, CameraUnavailableError)
                else "device_command_failed",
            ) from err

    @property
    def is_on(self) -> bool | None:
        return None if self.coordinator.control_state_uncertain("is_on") else self.coordinator.is_on

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        profile = self.coordinator.native_presentation_profile
        modes = set()
        if profile.supports_rgb:
            modes.add(ColorMode.RGB)
        if profile.supports_color_temperature:
            modes.add(ColorMode.COLOR_TEMP)
        return modes or {
            ColorMode.BRIGHTNESS
            if profile.can_read(ReadDomain.BRIGHTNESS) or "brightness" in (profile.command_operations or ())
            else ColorMode.ONOFF
        }

    @property
    def assumed_state(self) -> bool:
        return (
            self.coordinator.control_state_uncertain()
            or not self.coordinator.profile.can_read(ReadDomain.POWER)
            or self.coordinator.projector_mode_active
            and not self.coordinator.projector_appearance_observed
        )

    @property
    def brightness(self) -> int | None:
        if self.supported_color_modes == {ColorMode.ONOFF} or (
            self.coordinator.control_state_uncertain("brightness_pct")
        ):
            return None
        return round(self.coordinator.brightness_pct * 255 / 100)

    def _dynamic_effect_active(self) -> bool:
        mode = self.coordinator.color_mode
        return mode in (
            ParsedMode.SCENE,
            ParsedMode.DIY,
            ParsedMode.MUSIC,
            ParsedMode.VIDEO,
        ) or (
            mode not in (None, ParsedMode.COLOUR)
            and (bool(self.coordinator.profile.main_colour_sources) or self.effect not in (None, EFFECT_OFF))
        )

    @property
    def color_mode(self) -> ColorMode | None:
        coordinator = self.coordinator
        if coordinator.control_state_uncertain("color_mode"):
            return ColorMode.UNKNOWN
        if self.supported_color_modes == {ColorMode.ONOFF}:
            return ColorMode.ONOFF
        if self.supported_color_modes == {ColorMode.BRIGHTNESS}:
            return ColorMode.BRIGHTNESS
        if coordinator.profile.projector_grammar is not None and coordinator.projector_mode_active:
            return ColorMode.RGB
        # Colour attributes are hidden while an effect runs; the remembered colour returns when it clears.
        if self._dynamic_effect_active():
            supported = self.supported_color_modes
            if ColorMode.BRIGHTNESS in supported or (
                self.effect not in (None, EFFECT_OFF) and not supported.isdisjoint(COLOR_MODES_BRIGHTNESS)
            ):
                return ColorMode.BRIGHTNESS
            if self._attr_color_mode in supported:
                return self._attr_color_mode
            return ColorMode.RGB if ColorMode.RGB in supported else ColorMode.COLOR_TEMP
        if coordinator.static_color_unknown():
            return ColorMode.UNKNOWN
        if coordinator.profile.main_colour_sources:
            colours = main_source_colours(coordinator)
            if not colours:
                return ColorMode.UNKNOWN
            return ColorMode.COLOR_TEMP if len(set(colours)) == 1 and type(colours[0]) is int else ColorMode.RGB
        if coordinator.color_mode in (None, ParsedMode.COLOUR):
            if coordinator.color_temp_unknown:
                return ColorMode.COLOR_TEMP
            if coordinator.color_temp_kelvin is not None and coordinator.color_temp_kelvin_source != "initial":
                return ColorMode.COLOR_TEMP
            if (
                coordinator.rgb_color_source != "initial"
                or coordinator.color_temp_kelvin is None
                and coordinator.color_temp_kelvin_source == "observed"
                and coordinator.profile.static_readback_zero_kelvin_is_rgb
            ):
                return ColorMode.RGB
        if self._attr_color_mode in self.supported_color_modes:
            return self._attr_color_mode
        return ColorMode.RGB if ColorMode.RGB in self.supported_color_modes else ColorMode.COLOR_TEMP

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        if self._dynamic_effect_active():
            return None
        if self.coordinator.profile.projector_grammar is not None and self.coordinator.projector_mode_active:
            from .projector_runtime import source_state

            return source_state(self.coordinator, "aurora")[2]
        if self.coordinator.profile.main_colour_sources:
            value = main_source_colour(self.coordinator)
            return value if isinstance(value, tuple) and self.color_mode == ColorMode.RGB else None
        if (
            self.coordinator.profile.supports_segments
            and self.coordinator.segment_state_source == "observed"
            and self.coordinator.rgb_color_source != "observed"
            and len(set(self.coordinator.segment_colors)) > 1
        ):
            return None
        return self.coordinator.rgb_color if self.color_mode == ColorMode.RGB else None

    @property
    def min_color_temp_kelvin(self) -> int:
        return self.coordinator.native_presentation_profile.min_color_temp_kelvin

    @property
    def max_color_temp_kelvin(self) -> int:
        return self.coordinator.native_presentation_profile.max_color_temp_kelvin

    @property
    def color_temp_kelvin(self) -> int | None:
        if self._dynamic_effect_active():
            return None
        if self.coordinator.profile.projector_grammar is not None and self.coordinator.projector_mode_active:
            return None
        if self.coordinator.profile.main_colour_sources:
            value = main_source_colour(self.coordinator)
            return value if type(value) is int and self.color_mode == ColorMode.COLOR_TEMP else None
        kelvin = self.coordinator.color_temp_kelvin
        if kelvin is None or self.color_mode != ColorMode.COLOR_TEMP:
            return None
        if self.coordinator.color_temp_kelvin_source == "observed":
            return kelvin
        return normalize_kelvin(kelvin, self.coordinator.native_presentation_profile)

    @property
    def effect(self) -> str | None:
        if self.coordinator.control_state_uncertain("color_mode"):
            return None
        active_workspace = self._matching_active_workspace()
        if active_workspace is not None:
            return "Custom"
        entries = self._selector_entries(active_custom=False)
        if active_saved := self._active_saved_effect():
            return next(
                (
                    entry.display_label
                    for entry in entries
                    if entry.source == "saved" and entry.item is not None and entry.item.id == active_saved.id
                ),
                EFFECT_OFF,
            )
        active = next(
            (
                entry
                for entry in entries
                if (entry.source == "video" and entry.value == self.coordinator.video_mode)
                or (entry.source == "music" and entry.value == self.coordinator.music_mode)
                or (entry.source == "scene" and entry.value == self.coordinator.effect)
            ),
            None,
        )
        if active is not None:
            return active.display_label
        return EFFECT_OFF if self.effect_list else None

    @property
    def supported_features(self) -> LightEntityFeature:
        return LightEntityFeature.EFFECT if self.effect_list else LightEntityFeature(0)

    @property
    def effect_list(self) -> list[str]:
        if not supported_effect_categories(
            self.coordinator.model, profile=self.coordinator.native_presentation_profile
        ):
            return []
        active_custom = self._matching_active_workspace() is not None
        entries = self._selector_entries(active_custom=active_custom)
        if not entries and not active_custom and not self._effect_categories:
            return []
        custom = ["Custom"] if active_custom else []
        return [
            EFFECT_OFF,
            *custom,
            *(entry.display_label for entry in entries),
        ]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        uncertain = self.coordinator.unconfirmed_state_fields()
        if uncertain:
            attrs["unconfirmed_state_fields"] = sorted(uncertain)
        if (scene_code := self.coordinator.unknown_scene_code) is not None:
            attrs["unknown_scene_code"] = scene_code
        if self.coordinator.profile.supports_segments:
            attrs["segment_colors"] = (
                None
                if "color" in uncertain or self._dynamic_effect_active()
                else [list(color) for color in self.coordinator.segment_colors]
            )
            attrs["segment_brightness"] = (
                list(self.coordinator.segment_brightness)
                if "color" not in uncertain
                and not self._dynamic_effect_active()
                and (
                    self.coordinator.profile.supports_segment_brightness or self.coordinator.segment_brightness_readable
                )
                else None
            )
            attrs["segment_state_source"] = "unknown" if "color" in uncertain else self.coordinator.segment_state_source
        return attrs

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        if self.coordinator.control_state_uncertain("color", "color_mode") or self._dynamic_effect_active():
            return None
        if self.color_mode is ColorMode.COLOR_TEMP and self.coordinator.color_temp_kelvin is not None:
            return _StaticColorRestoreData(
                ColorMode.COLOR_TEMP,
                color_temp_kelvin=self.coordinator.color_temp_kelvin,
            )
        if self.color_mode is ColorMode.RGB:
            return _StaticColorRestoreData(ColorMode.RGB, rgb_color=self.coordinator.rgb_color)
        return None

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.coordinator.color_mode is ParsedMode.COLOUR:
            supported = self.supported_color_modes
            if self.coordinator.color_temp_kelvin is not None and ColorMode.COLOR_TEMP in supported:
                self._attr_color_mode = ColorMode.COLOR_TEMP
            elif ColorMode.RGB in supported:
                self._attr_color_mode = ColorMode.RGB
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._effect_backend is not None:
            application = self._effect_backend.application
            self.async_on_remove(
                application.subscribe_library(
                    self._library_updated,
                )
            )
            self._library_updated(application.library_snapshot())
        await self._async_restore_static_color()
        await self._async_restore_segments()
        await self._async_restore_brightness()

    async def _async_restore_brightness(self) -> None:
        coordinator = self.coordinator
        if (
            coordinator.profile.can_read(ReadDomain.BRIGHTNESS)
            or "brightness" not in (coordinator.profile.command_operations or ())
            or coordinator.control_write_attempts
        ):
            return
        if (last_state := await self.async_get_last_state()) is None or coordinator.control_write_attempts:
            return
        value = last_state.attributes.get(ATTR_BRIGHTNESS)
        if type(value) is int and 0 <= value <= 255:
            coordinator._install_restored_brightness(round(brightness_to_value((1, 100), value)))

    def _library_updated(self, snapshot: LibrarySnapshot) -> None:
        self._library_snapshot = snapshot
        self.async_write_ha_state()

    def _active_saved_effect(self) -> LibraryItem | None:
        if self._effect_backend is None or self._config_entry_id is None:
            return None
        observed = self._effect_backend.device_cache.get(self._config_entry_id)
        hint = observed.active_effect if observed is not None else None
        if hint is None or hint.source_kind != "saved_effect" or hint.item_id is None:
            return None
        if self._matching_active_workspace() is not None:
            return None
        if hint.observable_signature not in observable_signatures_for_coordinator(self.coordinator):
            return None
        item = next(
            (
                item
                for item in self._library_snapshot.items
                if item.id == hint.item_id and item.content_hash == hint.content_hash
            ),
            None,
        )
        return item if item is not None and self._saved_effect_visible(item) else None

    def _selector_entries(
        self, *, active_custom: bool | None = None, profile: ModelProfile | None = None
    ) -> tuple[EffectSelectorEntry, ...]:
        if active_custom is None:
            active_custom = self._matching_active_workspace() is not None
        model = self.coordinator.model
        profile = self.coordinator.native_presentation_profile if profile is None else profile
        canonical_model = resolve_model(model) or model
        registered_profile = MODEL_PROFILES.get(canonical_model)
        legacy_model = registered_profile.legacy_scene_catalogue_sku if registered_profile is not None else None
        configured_categories = getattr(self.coordinator, "effect_categories", None)
        categories = (
            configured_categories if isinstance(configured_categories, frozenset) else frozenset(EFFECT_CATEGORIES)
        ) & frozenset(supported_effect_categories(model, profile=profile))
        prefix_effect_names = getattr(self.coordinator, "prefix_effect_names", False) is True
        always_include_custom_effects = getattr(self.coordinator, "always_include_custom_effects", False) is True
        native_categories = set(categories)
        families = getattr(self.coordinator, "effect_families", None)
        if isinstance(families, frozenset):
            if EFFECT_FAMILY_SCENES not in families:
                native_categories.discard(EFFECT_CATEGORY_SCENES)
            if EFFECT_FAMILY_MUSIC not in families:
                native_categories.discard(EFFECT_CATEGORY_REACTIVE)
            if EFFECT_FAMILY_VIDEO not in families:
                native_categories.discard(EFFECT_CATEGORY_VIDEO)
        defaults = (
            self._effect_backend.template_defaults
            if profile.video_modes and self._effect_backend is not None and self._config_entry_id is not None
            else None
        )
        references = (
            self._library_snapshot,
            profile,
            registered_profile,
            MODEL_EFFECT_CATALOGUES.get(canonical_model),
            effect_contracts.RELEASE_CAPABILITY_CONTRACT,
            defaults,
        )
        context = (
            model,
            categories,
            prefix_effect_names,
            always_include_custom_effects,
            active_custom,
            native_categories,
            self.coordinator._profile_generation,
            tuple(getattr(self.coordinator, field, None) for field in sorted(video_identity_fields(profile))),
            self.coordinator.pact_type,
            self.coordinator.pact_code,
            self.coordinator.camera_health in {"absent", "incompatible"},
            self.coordinator.camera_status in {"absent", "incompatible"},
            defaults.generation if defaults is not None else 0,
        )
        catalogues = (
            MODEL_SCENES.get(canonical_model, {}),
            MODEL_SCENE_LABELS.get(canonical_model, {}),
            MODEL_SCENE_ALIASES.get(canonical_model, {}),
            *(
                (MODEL_SCENES.get(legacy_model, {}), MODEL_SCENE_LABELS.get(legacy_model, {}))
                if legacy_model is not None
                else ()
            ),
        )
        for index, cached in enumerate(self._selector_cache):
            if cached.matches(references, context, catalogues):
                if index:
                    self._selector_cache = (cached, self._selector_cache[0])
                return cached.entries

        def available(content: object) -> bool:
            try:
                validate_video_request(self.coordinator, content, require_confirmation=False)
            except ValueError:
                return False
            return True

        video_modes = profile.video_modes
        try:
            require_video_mode(profile, self.coordinator)
        except CameraUnavailableError:
            video_modes = ()
        if defaults is not None and self._config_entry_id is not None:
            video_modes = tuple(
                mode
                for mode in video_modes
                if (stored := defaults.get(self._config_entry_id, f"template:video:{mode}")) is None
                or stored.model != model
                or available(stored.content)
            )
        available_items = tuple(item for item in self._library_snapshot.items if available(item.content))
        entries = effect_selector_entries(
            model,
            categories,
            available_items,
            prefix_effect_names=prefix_effect_names,
            always_include_custom_effects=always_include_custom_effects,
            active_custom=active_custom,
            native_categories=frozenset(native_categories),
            profile=profile,
            video_modes=video_modes,
        )
        cached = _SelectorCacheEntry(references, context, tuple(dict(values) for values in catalogues), entries)
        self._selector_cache = (cached, *self._selector_cache[:1])
        return entries

    def _matching_active_workspace(self) -> Any | None:
        if not supported_effect_categories(self.coordinator.model, profile=self.coordinator.profile):
            return None
        if self._effect_backend is None or self._config_entry_id is None:
            return None
        active_workspaces = getattr(self._effect_backend, "active_workspaces", None)
        workspace = active_workspaces.get(self._config_entry_id) if active_workspaces is not None else None
        return workspace if active_workspace_matches(self.coordinator, workspace) else None

    def _saved_effect_visible(self, item: LibraryItem) -> bool:
        return saved_effect_visible(
            item,
            self.coordinator.model,
            self._effect_categories,
            profile=self.coordinator.profile,
            always_include_custom_effects=getattr(self.coordinator, "always_include_custom_effects", False) is True,
        )

    @property
    def _effect_categories(self) -> frozenset[str]:
        categories = getattr(self.coordinator, "effect_categories", None)
        return (categories if isinstance(categories, frozenset) else frozenset(EFFECT_CATEGORIES)) & frozenset(
            supported_effect_categories(self.coordinator.model, profile=self.coordinator.profile)
        )

    @property
    def _can_restore_static_color(self) -> bool:
        coordinator = self.coordinator
        return (
            coordinator.color_mode in (None, ParsedMode.COLOUR)
            and coordinator.effect is None
            and coordinator.diy_code is None
            and coordinator.music_mode == "off"
            and coordinator.video_mode == "off"
            and not coordinator.control_state_uncertain("color", "color_mode")
            and coordinator.segment_state_source != "optimistic"
            and coordinator.rgb_color_source not in {"observed", "optimistic"}
            and coordinator.color_temp_kelvin_source not in {"observed", "optimistic"}
        )

    async def _async_restore_static_color(self) -> None:
        coordinator = self.coordinator
        supports_static_restore = bool(self.supported_color_modes.intersection({ColorMode.RGB, ColorMode.COLOR_TEMP}))
        if not supports_static_restore or not self._can_restore_static_color:
            return
        mode_revision = coordinator._field_revisions.get("color_mode", 0)
        if (last_state := await self.async_get_last_state()) is None:
            return
        if (
            not supports_static_restore
            or not self._can_restore_static_color
            or coordinator._field_revisions.get("color_mode", 0) != mode_revision
            or last_state.attributes.get(ATTR_EFFECT) not in (None, EFFECT_OFF)
            or (
                isinstance(unconfirmed := last_state.attributes.get("unconfirmed_state_fields"), list | tuple)
                and any(field in ("color", "color_mode") for field in unconfirmed)
            )
        ):
            return
        restored = _coerce_static_color(last_state.attributes, coordinator.profile)
        if restored is None and (extra_data := await self.async_get_last_extra_data()) is not None:
            restored = _coerce_static_color(extra_data.as_dict(), coordinator.profile)
        if (
            restored is None
            or not self._can_restore_static_color
            or coordinator._field_revisions.get("color_mode", 0) != mode_revision
        ):
            return
        restored_mode = restored.color_mode
        restored_rgb = restored.rgb_color
        restored_kelvin = restored.color_temp_kelvin
        if coordinator.segment_state_source == "observed":
            if (
                restored_kelvin is not None
                and coordinator.segment_colors
                and len(set(coordinator.segment_colors)) == 1
                and kelvin_rendering_matches(coordinator.segment_colors[0], restored_kelvin, coordinator.profile)
            ):
                coordinator.color_temp_kelvin = restored_kelvin
                coordinator.color_temp_kelvin_source = "restored"
                self._attr_color_mode = restored_mode
                coordinator.async_set_updated_data(coordinator.data or {})
            else:
                self._attr_color_mode = ColorMode.RGB
            return
        coordinator.install_static_color(rgb=restored_rgb, kelvin=restored_kelvin, source="restored")
        self._attr_color_mode = restored_mode
        coordinator.async_set_updated_data(coordinator.data or {})

    async def _async_restore_segments(self) -> None:
        coordinator = self.coordinator
        count = coordinator.profile.segment_count
        if not count or coordinator.segment_state_source != "initial":
            return
        if not self._can_restore_static_color or self._dynamic_effect_active():
            return
        mode_revision = coordinator._field_revisions.get("color_mode", 0)
        if (last_state := await self.async_get_last_state()) is None:
            return
        if (
            not self._can_restore_static_color
            or coordinator.segment_state_source != "initial"
            or coordinator._field_revisions.get("color_mode", 0) != mode_revision
            or last_state.attributes.get(ATTR_EFFECT) not in (None, EFFECT_OFF)
        ):
            return
        restored = _coerce_segment_colors(last_state.attributes.get("segment_colors"), count)
        brightness = _coerce_segment_brightness(last_state.attributes.get("segment_brightness"), count)
        if restored is None or brightness is None:
            return
        coordinator.mark_segment_state_restored(restored, brightness)
        coordinator.async_set_updated_data(coordinator.data or {})

    async def _refresh_with_retry(
        self,
        *,
        expected_on: bool | None = None,
        expected_brightness: int | None = None,
        expected_rgb_color: tuple[int, int, int] | None = None,
        expected_color_temp_kelvin: int | None = None,
        expected_video_mode: str | None = None,
        expected_video_full_screen: bool | None = None,
        expected_video_saturation: int | None = None,
        expected_video_sound_effects: bool | None = None,
        expected_video_sound_effects_softness: int | None = None,
        retry_command: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        profile = self.coordinator.profile
        color_readable = profile.supports_color_mode_readback
        request = RefreshRequest(
            on=expected_on if profile.can_read(ReadDomain.POWER) else None,
            brightness=expected_brightness if profile.can_read(ReadDomain.BRIGHTNESS) else None,
            rgb_color=expected_rgb_color if color_readable and profile.static_readback_echoes_color else None,
            color_temp_kelvin=expected_color_temp_kelvin if color_readable and profile.static_readback_kelvin else None,
            video_mode=expected_video_mode if color_readable else None,
            video_full_screen=expected_video_full_screen if color_readable else None,
            video_saturation=expected_video_saturation if color_readable else None,
            video_sound_effects=expected_video_sound_effects if color_readable else None,
            video_sound_effects_softness=expected_video_sound_effects_softness if color_readable else None,
        )
        if not request.field_expectations(profile):
            return
        confirm = partial(self.coordinator.refresh_state, request)
        confirmed = await confirm()
        if confirmed is not False:
            return
        if retry_command is not None:
            await retry_command()
        if await confirm() is False:
            raise RuntimeError(f"Failed to confirm state for {self.coordinator.model}")

    def _notify_state_changed(self) -> None:
        if self._platform_state is not EntityPlatformState.REMOVED:
            self.async_write_ha_state()
        self.coordinator.async_set_updated_data(self.coordinator.data or {})

    def _mark_interrupted_request(self, request: ControlWriteRequest) -> None:
        request.mark_interrupted()
        _LOGGER.warning(
            "Govee %s (%s) %s request was interrupted after a write was attempted; "
            "the light may have partially changed",
            self.coordinator.model,
            self.entity_id or "light",
            request.phase,
        )
        self.coordinator.async_set_updated_data(self.coordinator.data or {})

    async def _async_supersede_preview(self) -> None:
        preview = getattr(self._effect_backend, "preview", None) if self._effect_backend is not None else None
        if preview is not None and self._config_entry_id is not None:
            await preview.async_supersede_device(
                self._config_entry_id,
                reason="home_assistant_control",
            )

    def _clear_active_workspace(self) -> None:
        active_workspaces = (
            getattr(self._effect_backend, "active_workspaces", None) if self._effect_backend is not None else None
        )
        if active_workspaces is not None and self._config_entry_id is not None:
            active_workspaces.clear(self._config_entry_id)

    def _clear_active_effect_origin(self) -> None:
        if self._effect_backend is not None and self._config_entry_id is not None:
            self._effect_backend.engine.clear_active_origin(self._config_entry_id)

    def _require_support(self, service: str, *, supported: bool) -> None:
        if supported:
            return
        model = self.coordinator.model
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unsupported_model",
            translation_placeholders={"service": service, "model": model},
        )

    def _compile_template_default(self, template_id: str) -> CompiledMusicProfile | CompiledVideoProfile | None:
        template_defaults = (
            getattr(self._effect_backend, "template_defaults", None) if self._effect_backend is not None else None
        )
        if template_defaults is None or self._config_entry_id is None:
            return None
        stored = template_defaults.get(self._config_entry_id, template_id)
        if stored is None or stored.model != self.coordinator.model:
            return None
        item = LibraryItem.new(template_id, stored.content)
        compiled = compile_application(item, self.coordinator.model, profile=self.coordinator.profile)
        validate_video_request(self.coordinator, item.content, require_confirmation=False)
        if not isinstance(compiled, CompiledMusicProfile | CompiledVideoProfile):
            raise RuntimeError("native selector template default did not compile to a native profile")
        return compiled

    async def _prepare_effect(
        self,
        effect_name: str,
        *,
        effect_guards: list[Callable[[], None]] | None = None,
        resident_video: list[ResidentVideoSelection] | None = None,
    ) -> Callable[[], Awaitable[None]]:
        key = normalise_effect_name(effect_name)
        coordinator = self.coordinator
        profile = coordinator.profile
        authorization = coordinator._authorization_profile()
        try:
            selected = resolve_effect_selector(self._selector_entries(), effect_name)
            if selected is None and (
                profile.scene_identity_fields or get_profile(coordinator.model).profile_pact_dependent
            ):
                ceiling = get_profile(coordinator.model).scene_command_versions
                if ceiling != profile.scene_command_versions:
                    candidate = resolve_effect_selector(
                        self._selector_entries(profile=replace(profile, scene_command_versions=ceiling)), effect_name
                    )
                    if candidate is not None and candidate.source == "scene":
                        selected = candidate
            authorization = coordinator._authorization_profile()
            if selected is None and (
                authorization.basic_controls_only or authorization.command_operations == frozenset()
            ):
                candidate = resolve_effect_selector(
                    self._selector_entries(profile=get_profile(coordinator.model)), effect_name
                )
                if candidate is not None and candidate.source in {"video", "music"}:
                    selected = candidate
        except EffectValidationError as exc:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_effect",
                translation_placeholders={"effect": effect_name},
            ) from exc
        if selected is not None and selected.source == "scene":
            scene = MODEL_SCENES[coordinator.model][selected.value]
            scene_default = (
                scene_default_for(
                    self._effect_backend.scene_defaults,
                    self._config_entry_id,
                    coordinator.model,
                    selected.value,
                    scene,
                )
                if self._effect_backend is not None and self._config_entry_id is not None
                else None
            )
            authored_palette = scene_default is not None and scene.scene_type == 1
            template = CatalogueRef(coordinator.model, scene.scene_id, scene.effect_id)
            content = (
                decode_palette_scene(
                    template,
                    scene_default.canonical_body,
                    speed_index=scene_default.speed_index,
                )
                if authored_palette and scene_default is not None
                else BuiltinScene(template)
            )
            profile = await async_prepare_effect_profile(
                coordinator,
                intent=ControlIntent.BACKGROUND,
                content=content,
            )
            geometry_authority = (
                configured_scene_geometry_authority(coordinator) if native_scene_uses_geometry(scene, profile) else None
            )
            authored_route = (
                profile.command_grammar,
                profile.effect_grammar,
                profile.selector_only_scene_bits,
                profile.authored_palette_scene_selector,
            )

            def check_scene() -> None:
                current = coordinator.effect_authorization_profile
                require_scene_command_identity(coordinator, scene)
                scene_for_profile(scene, current)
                require_scene_geometry_authority(geometry_authority, coordinator)
                if authored_palette:
                    require_effect_route(coordinator.model, CapabilityWorkflow.EDITED_PALETTE_SCENES, profile=current)
                    if authored_route != (
                        current.command_grammar,
                        current.effect_grammar,
                        current.selector_only_scene_bits,
                        current.authored_palette_scene_selector,
                    ):
                        raise ValueError("Authored palette scene route changed during preparation")

            if effect_guards is not None:
                effect_guards.append(check_scene)
            require_effect_route(coordinator.model, CapabilityWorkflow.NATIVE_SCENES, profile=profile)
            if authored_palette:
                require_effect_route(coordinator.model, CapabilityWorkflow.EDITED_PALETTE_SCENES, profile=profile)
            build_native_scene_packets(
                coordinator.model,
                scene,
                speed_index=scene_default.speed_index if scene_default is not None else None,
                canonical_body=scene_default.canonical_body if scene_default is not None else None,
                profile=profile,
                authored_palette=authored_palette,
            )
            if authored_palette:
                return partial(
                    coordinator._async_apply_native_scene_locked,
                    selected.value,
                    scene_entry=scene,
                    speed_index=scene_default.speed_index if scene_default is not None else None,
                    canonical_body=scene_default.canonical_body if scene_default is not None else None,
                    verify=False,
                    intent=ControlIntent.USER,
                    authored_palette=True,
                    on_write=self._clear_active_effect_origin,
                )
            return partial(
                coordinator._async_apply_native_scene_locked,
                selected.value,
                scene_entry=scene,
                speed_index=scene_default.speed_index if scene_default is not None else None,
                canonical_body=scene_default.canonical_body if scene_default is not None else None,
                verify=False,
                intent=ControlIntent.USER,
            )
        if (
            selected is not None
            and selected.source in {"video", "music"}
            and coordinator.identity_gated_controls
            and (authorization.basic_controls_only or authorization.command_operations == frozenset())
        ):
            if coordinator._client is None or not coordinator._client.is_connected:
                async with async_control_intent(coordinator, ControlIntent.BACKGROUND):
                    async with coordinator._lock:
                        await coordinator._ensure_connected()
            authorization = coordinator._authorization_profile()
            if authorization.basic_controls_only or authorization.command_operations == frozenset():
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
            selected = resolve_effect_selector(self._selector_entries(profile=coordinator.profile), effect_name)
            if selected is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_effect",
                    translation_placeholders={"effect": effect_name},
                )
        if selected is not None and selected.source == "video":
            compiled = self._compile_template_default(f"template:video:{selected.value}")
            controls = video_mode_controls(coordinator.profile)
            if isinstance(compiled, CompiledVideoProfile):
                controls |= requested_video_controls(compiled)
            await async_require_video_controls(coordinator, controls)
            if compiled is not None:
                prepared_video = None
                if isinstance(compiled, CompiledVideoProfile):
                    prepared_video = await async_preflight_compiled_profile(coordinator, compiled)
                    controls = requested_video_controls(compiled)
                    requested_values = {
                        field: getattr(compiled, field)
                        for field in ("full_screen", "saturation", "sound_effects", "sound_effects_softness")
                        if getattr(compiled, field) is not None
                    }
                    if (
                        resident_video is not None
                        and compiled.progress_total == 1
                        and compiled.relative_brightness is None
                        and compiled.blank_screen_policy is None
                    ):
                        resident_video.append(ResidentVideoSelection(compiled.mode, requested_values))

                    def check_default() -> None:
                        require_video_controls(coordinator.profile, coordinator, controls)
                        prepared_video.require_current(coordinator)

                    if effect_guards is not None:
                        effect_guards.append(check_default)
                return partial(
                    async_apply_compiled_profile,
                    coordinator,
                    compiled,
                    on_write=self._clear_active_effect_origin,
                    prepared_video=prepared_video,
                )
            _, _, _, check_retained, _ = await async_prepare_video_mode(
                coordinator, mode=selected.value, requested_values={}
            )
            if resident_video is not None:
                resident_video.append(ResidentVideoSelection(selected.value, {}))
            if effect_guards is not None:
                effect_guards.append(check_retained)

            async def apply_video() -> None:
                check_retained()
                await apply_active_video_mode(
                    coordinator,
                    mode=selected.value,
                    requested_values={},
                    on_write=self._clear_active_effect_origin,
                )

            return apply_video
        if selected is not None and selected.source == "music":
            compiled = self._compile_template_default(f"template:music:{selected.value}")
            if compiled is not None:
                if effect_guards is not None:
                    effect_guards.append(lambda: validate_compiled_geometry(compiled, coordinator.profile, coordinator))
                return partial(
                    async_apply_compiled_profile,
                    coordinator,
                    compiled,
                    on_write=self._clear_active_effect_origin,
                )
            variant = music_variant(
                coordinator.profile,
                music_code_for(coordinator.model, selected.value, profile=coordinator.profile),
            )
            prepare_music_request(
                coordinator.model,
                selected.value,
                coordinator.music_sensitivity,
                coordinator.music_color
                if coordinator.profile.supports_music_color and (variant is None or variant.supports_fixed_colour)
                else None,
                coordinator.music_calm if variant and variant.supports_style else False,
                {},
                include_parameters=coordinator.profile.music_upload_before_selector
                or bool(variant and variant.supports_style),
                profile=coordinator.profile,
            )
            return partial(
                coordinator.async_select_music_slug, selected.value, on_write=self._clear_active_effect_origin
            )
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_effect",
            translation_placeholders={"effect": key},
        )

    def _validate_basic_request(self, kwargs: Mapping[str, Any], *, profile: ModelProfile | None = None) -> None:
        profile = self.coordinator.profile if profile is None else profile
        model = self.coordinator.model
        with self._rollback():
            if ATTR_BRIGHTNESS in kwargs:
                packet_profile = profile if profile.command_operation_supported("brightness") else get_profile(model)
                self._require_support(
                    "brightness",
                    supported=packet_profile.command_operation_supported("brightness"),
                )
                pct = max(1, round(brightness_to_value((1, 100), kwargs[ATTR_BRIGHTNESS])))
                require_profile_packet(build_brightness(pct, model, profile=packet_profile), packet_profile)
            if ATTR_RGB_COLOR in kwargs:
                red, green, blue = kwargs[ATTR_RGB_COLOR]
                if not profile.main_colour_sources:
                    require_profile_packet(build_color_rgb(red, green, blue, model, profile=profile), profile)
            if ATTR_COLOR_TEMP_KELVIN in kwargs and not profile.main_colour_sources:
                require_profile_packet(
                    build_color_temp(kwargs[ATTR_COLOR_TEMP_KELVIN], model, profile=profile), profile
                )

    def _prepare_source_colour_request(self, kwargs: Mapping[str, Any]) -> PreparedSourceColour | None:
        coordinator = self.coordinator
        if not coordinator.profile.main_colour_sources or not kwargs.keys() & {ATTR_RGB_COLOR, ATTR_COLOR_TEMP_KELVIN}:
            return None
        with self._rollback():
            return prepare_source_colour(
                coordinator,
                coordinator.profile.main_colour_sources,
                SourceTurnOnRequest(
                    rgb_color=tuple(kwargs[ATTR_RGB_COLOR]) if ATTR_RGB_COLOR in kwargs else None,
                    kelvin=normalize_kelvin(kwargs[ATTR_COLOR_TEMP_KELVIN], coordinator.profile)
                    if ATTR_COLOR_TEMP_KELVIN in kwargs
                    else None,
                ),
            )

    async def async_turn_on(self, **kwargs: Any) -> None:
        pending = self._pending_turn_on or {}
        if kwargs.keys() & _LIGHT_MODE_ATTRS:
            pending = {key: value for key, value in pending.items() if key not in _LIGHT_MODE_ATTRS}
        self._pending_turn_on = {**pending, **kwargs}
        await self._async_latest(self._async_send_pending_turn_on, "power")

    async def _async_send_pending_turn_on(self) -> None:
        kwargs, self._pending_turn_on = self._pending_turn_on or {}, None
        await self._async_handle_turn_on(**kwargs)

    async def _async_prepare_brightness_wire_guard(self, pct: int) -> Callable[[], None]:
        coordinator = self.coordinator

        def qualify_packet() -> bytes:
            packet = build_brightness(pct, coordinator.model, profile=coordinator.profile)
            require_profile_packet(packet, coordinator.profile)
            coordinator._validate_authorized_packet(packet)
            transform = coordinator.profile.outbound_transform
            return transform(packet) if transform is not None else packet

        def guard() -> None:
            coordinator._reconcile_authorization()
            if qualify_packet() != prepared_wire_packet:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")

        coordinator._reconcile_authorization()
        try:
            prepared_wire_packet = qualify_packet()
            return guard
        except HomeAssistantError, ValueError:
            pass
        async with async_control_intent(coordinator, ControlIntent.BACKGROUND):
            async with coordinator._lock:
                client = await coordinator._ensure_connected()
                try:
                    prepared_wire_packet = qualify_packet()
                except HomeAssistantError, ValueError:
                    declared = get_profile(coordinator.model)
                    if declared.requires_pact_confirmation:
                        await coordinator._async_require_identity(client, frozenset({"pact"}))
                        coordinator._resolve_device_profile(preserve_state=True)
                        coordinator._reconcile_authorization()
                    try:
                        prepared_wire_packet = qualify_packet()
                    except HomeAssistantError, ValueError:
                        await coordinator._async_require_identity(client, coordinator.profile.profile_identity_fields)
                        coordinator._resolve_device_profile(preserve_state=True)
                        coordinator._reconcile_authorization()
                        prepared_wire_packet = qualify_packet()
                coordinator._renew_foreground_lease()
        return guard

    async def _async_handle_turn_on(self, **kwargs: Any) -> None:
        selected = None
        selected_scene_requested = False
        if ATTR_EFFECT in kwargs:
            effect_name = str(kwargs[ATTR_EFFECT])
            try:
                selected = resolve_effect_selector(
                    self._selector_entries(profile=self.coordinator.native_presentation_profile),
                    effect_name,
                )
            except EffectValidationError:
                selected = None
            selected_scene_requested = selected is not None and (
                selected.source == "scene"
                or selected.source == "saved"
                and selected.item is not None
                and effect_content_workflow(selected.item.content)
                in {"native_scenes", "edited_palette_scenes", "layered_scenes", "workshop"}
            )
        revision_dependent_requested = (
            ATTR_RGB_COLOR in kwargs
            or ATTR_COLOR_TEMP_KELVIN in kwargs
            or selected_scene_requested
            or normalise_effect_name(str(kwargs.get(ATTR_EFFECT, ""))) == EFFECT_OFF
            and not self.coordinator.profile.partition_segment_writes
        )
        requires_turn_on_preparation = revision_dependent_requested or ATTR_BRIGHTNESS in kwargs
        if requires_turn_on_preparation and not (
            self.coordinator.profile.brightness_zero_turns_off and kwargs.get(ATTR_BRIGHTNESS) == 0
        ):
            selected_scene_uses_geometry = False
            if selected_scene_requested and selected is not None:
                if selected.source == "scene":
                    selected_scene_uses_geometry = native_scene_uses_geometry(
                        MODEL_SCENES[self.coordinator.model][selected.value],
                        self.coordinator.native_presentation_profile,
                    )
                elif selected.item is not None:
                    template = getattr(selected.item.content, "template", None)
                    resolved = resolve_scene_target(self.coordinator.model, template) if template is not None else None
                    selected_scene_uses_geometry = resolved is None or native_scene_uses_geometry(
                        resolved[1], self.coordinator.native_presentation_profile
                    )
                else:
                    selected_scene_uses_geometry = True
            geometry_requested = bool(
                kwargs.keys() & {ATTR_RGB_COLOR, ATTR_COLOR_TEMP_KELVIN}
                or selected_scene_uses_geometry
                or self.coordinator.profile.configured_string_counts
                and ATTR_EFFECT in kwargs
                and normalise_effect_name(str(kwargs[ATTR_EFFECT])) == EFFECT_OFF
            )
            with self.coordinator._reserve_geometry_read() if geometry_requested else nullcontext():
                if geometry_requested:
                    async with self.coordinator.async_mask_transaction():
                        profile = self.coordinator.profile
                        pending_identity = profile.basic_controls_only and bool(profile.profile_identity_fields)
                        guard = None
                        if revision_dependent_requested and (
                            self.coordinator.identity_gated_controls
                            or get_profile(self.coordinator.model).static_identity_fields
                            or pending_identity
                        ):
                            profile = self.coordinator.profile
                            self._validate_basic_request(
                                kwargs,
                                profile=get_profile(self.coordinator.model)
                                if profile.basic_controls_only and bool(profile.profile_identity_fields)
                                else self.coordinator.native_presentation_profile,
                            )
                            guard = await self.coordinator.async_prepare_identity_gated_control()
                        await self._async_prepare_turn_on(native_write_guard=guard, **kwargs)
                else:
                    profile = self.coordinator.profile
                    pending_identity = profile.basic_controls_only and bool(profile.profile_identity_fields)
                    guard = None
                    if revision_dependent_requested and (
                        self.coordinator.identity_gated_controls
                        or get_profile(self.coordinator.model).static_identity_fields
                        or pending_identity
                    ):
                        self._validate_basic_request(
                            kwargs,
                            profile=get_profile(self.coordinator.model)
                            if pending_identity
                            else self.coordinator.native_presentation_profile,
                        )
                        guard = await self.coordinator.async_prepare_identity_gated_control()
                    await self._async_prepare_turn_on(native_write_guard=guard, **kwargs)
        else:
            await self._async_prepare_turn_on(**kwargs)

    async def _async_prepare_turn_on(
        self, *, native_write_guard: Callable[[], None] | None = None, **kwargs: Any
    ) -> None:
        if native_write_guard is not None:
            native_write_guard()
        active_workspace = self._matching_active_workspace()
        if self.coordinator.profile.brightness_zero_turns_off and kwargs.get(ATTR_BRIGHTNESS) == 0:
            await self._async_supersede_preview()
            async with async_control_intent(self.coordinator, ControlIntent.USER):
                await self._async_turn_off(clear_workspace_on_success=active_workspace is not None)
            return
        self._validate_basic_request(kwargs)
        if (
            ATTR_EFFECT in kwargs
            and normalise_effect_name(str(kwargs[ATTR_EFFECT])) == EFFECT_OFF
            and kwargs.keys() & {ATTR_RGB_COLOR, ATTR_COLOR_TEMP_KELVIN}
        ):
            kwargs = {key: value for key, value in kwargs.items() if key != ATTR_EFFECT}
        source_colour = self._prepare_source_colour_request(kwargs)
        custom_requested = (
            ATTR_EFFECT in kwargs
            and normalise_effect_name(str(kwargs[ATTR_EFFECT])) == normalise_effect_name("Custom")
            and active_workspace is not None
        )
        if custom_requested:
            kwargs = {key: value for key, value in kwargs.items() if key != ATTR_EFFECT}
            if not kwargs:
                return
        if ATTR_EFFECT in kwargs and (item := self._saved_effect(str(kwargs[ATTR_EFFECT]))) is not None:
            remaining = {key: value for key, value in kwargs.items() if key != ATTR_EFFECT}
            await self._async_apply_saved_item(
                item,
                turn_on_kwargs=remaining,
                native_write_guard=native_write_guard,
                source_colour=source_colour,
            )
            return
        clear_workspace = active_workspace is not None and (
            ATTR_RGB_COLOR in kwargs or ATTR_COLOR_TEMP_KELVIN in kwargs or ATTR_EFFECT in kwargs
        )
        if ATTR_EFFECT in kwargs and normalise_effect_name(str(kwargs[ATTR_EFFECT])) == EFFECT_OFF:
            await self._async_clear_effect(
                kwargs, clear_workspace=clear_workspace, native_write_guard=native_write_guard
            )
            return
        effect_guards: list[Callable[[], None]] = []
        resident_video: list[ResidentVideoSelection] = []
        prepared_effect = (
            await self._prepare_effect(
                str(kwargs[ATTR_EFFECT]),
                effect_guards=effect_guards,
                resident_video=resident_video if kwargs.keys() <= {ATTR_EFFECT, ATTR_BRIGHTNESS} else None,
            )
            if ATTR_EFFECT in kwargs
            else None
        )
        if native_write_guard is not None:
            native_write_guard()
        await self._async_supersede_preview()
        if native_write_guard is not None:
            native_write_guard()
        async with async_control_intent(self.coordinator, ControlIntent.USER):
            if resident_video and (guard := await resident_video[0].async_resume_guard(self.coordinator)) is not None:
                await self._async_turn_on(
                    effect_write_guard=guard,
                    native_write_guard=native_write_guard,
                    **{key: value for key, value in kwargs.items() if key != ATTR_EFFECT},
                )
                return
            async with (
                self.coordinator.async_mode_transition(purpose=ModeTransitionPurpose.SELECTION)
                if prepared_effect is not None
                else nullcontext()
            ):
                await self._async_turn_on(
                    clear_workspace_on_success=clear_workspace,
                    prepared_effect=prepared_effect,
                    effect_write_guard=effect_guards[0] if effect_guards else None,
                    native_write_guard=native_write_guard,
                    source_colour=source_colour,
                    **kwargs,
                )

    async def _async_clear_effect(
        self, kwargs: Mapping[str, Any], *, clear_workspace: bool, native_write_guard: Callable[[], None] | None
    ) -> None:
        coordinator = self.coordinator
        async with AsyncExitStack() as ownership:
            if coordinator.profile.configured_string_counts or coordinator.profile.segment_count_ic_divisor:
                ownership.enter_context(coordinator._reserve_geometry_read())
                await ownership.enter_async_context(coordinator.async_mask_transaction())
            guard = await coordinator.async_preflight_static_off()
            pct = (
                max(1, round(brightness_to_value((1, 100), kwargs[ATTR_BRIGHTNESS])))
                if ATTR_BRIGHTNESS in kwargs
                else None
            )
            async with (
                async_control_intent(coordinator, ControlIntent.USER),
                coordinator.async_mode_transition(purpose=ModeTransitionPurpose.RECOVERY),
                coordinator.async_prepare_static_recovery(guard, brightness_pct=pct) as prepared,
            ):
                await self._async_supersede_preview()
                if guard is not None:
                    guard()
                if native_write_guard is not None:
                    native_write_guard()
                if prepared is not None:
                    attempts = coordinator.control_write_attempts
                    try:
                        await coordinator.async_restore_pre_mode(prepared)
                    except HomeAssistantError:
                        raise
                    except Exception as error:
                        if coordinator.control_write_attempts == attempts:
                            raise
                        raise HomeAssistantError(
                            translation_domain=DOMAIN, translation_key="partial_command"
                        ) from error
                    if clear_workspace:
                        self._clear_active_workspace()
                    self._notify_state_changed()
                elif len(kwargs) > 1:
                    await self._async_turn_on(
                        clear_workspace_on_success=clear_workspace,
                        effect_write_guard=guard,
                        native_write_guard=native_write_guard,
                        **kwargs,
                    )

    async def _async_apply_saved_item(
        self,
        item: LibraryItem,
        *,
        operation_id: UUID | None = None,
        turn_on_kwargs: dict[str, Any] | None = None,
        diy_code: int | None = None,
        overwrite_confirmed: bool = False,
        native_write_guard: Callable[[], None] | None = None,
        source_colour: PreparedSourceColour | None = None,
    ) -> DeploymentRecord:
        assert self._effect_backend is not None
        assert self._config_entry_id is not None
        try:
            profile = await async_prepare_effect_profile(
                self.coordinator, intent=ControlIntent.BACKGROUND, content=item.content
            )
            if (
                profile.basic_controls_only or profile.command_operations == frozenset()
            ) and self.coordinator.identity_gated_controls:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="identity_not_ready")
            async with self._effect_backend.application.saved_effect_for_apply(
                str(item.id),
                expected_version=item.version,
            ) as current:
                compiled = compile_application(
                    current,
                    self.coordinator.model,
                    diy_code=resolve_diy_code(current, diy_code, model=self.coordinator.model, profile=profile),
                    profile=profile,
                )
                compiled = bind_compiled_geometry(compiled, self.coordinator)
                prepared_video = None
                if isinstance(compiled, CompiledVideoProfile):
                    await async_require_video_controls(
                        self.coordinator,
                        requested_video_controls(compiled) | video_mode_controls(self.coordinator.profile),
                    )
                    prepared_video = await async_preflight_compiled_profile(self.coordinator, compiled)

                from .effect_catalogue import diy_destination_range, diy_destination_route
                from .effect_diy_destination import (
                    async_prepare_diy_destination_consent,
                    compiled_requires_diy_destination_consent,
                    diy_destination_authority,
                    validate_diy_destination_consent,
                )

                async with (
                    async_control_intent(
                        self.coordinator,
                        ControlIntent.USER,
                    ),
                    self.coordinator.async_mode_transition(
                        purpose=None if isinstance(compiled, CompiledStaticRgb) else ModeTransitionPurpose.SELECTION
                    ),
                ):
                    destination_consent = None
                    if compiled_requires_diy_destination_consent(
                        compiled, self.coordinator.effect_authorization_profile
                    ):
                        if diy_code is None or not overwrite_confirmed:
                            raise ValueError("DIY destination and explicit overwrite confirmation are required")
                        minimum, maximum = diy_destination_range(self.coordinator.model)
                        destination_consent = await async_prepare_diy_destination_consent(
                            self.coordinator,
                            self._config_entry_id,
                            {
                                "config_entry_id": self._config_entry_id,
                                "model": self.coordinator.model,
                                "destination": diy_code,
                                "minimum": minimum,
                                "maximum": maximum,
                                "route": diy_destination_route(
                                    self.coordinator.model,
                                    self.coordinator.effect_authorization_profile,
                                ),
                                "authority": diy_destination_authority(self.coordinator),
                                "overwrite_confirmed": True,
                            },
                        )

                    def guard() -> None:
                        if native_write_guard is not None:
                            native_write_guard()
                        current_profile = self.coordinator.effect_authorization_profile
                        current_compiled = compiled
                        if current_profile != profile:
                            current_compiled = compile_application(
                                current,
                                self.coordinator.model,
                                diy_code=resolve_diy_code(
                                    current, diy_code, model=self.coordinator.model, profile=current_profile
                                ),
                                profile=current_profile,
                            )
                        if bind_compiled_geometry(current_compiled, self.coordinator) != compiled:
                            raise ValueError("Prepared saved effect route changed before write")
                        if prepared_video is not None:
                            prepared_video.require_current(self.coordinator)
                        validate_compiled_geometry(
                            compiled, self.coordinator.effect_authorization_profile, self.coordinator
                        )
                        validate_video_request(self.coordinator, current.content)
                        validate_diy_destination_consent(
                            self.coordinator,
                            compiled,
                            destination_consent,
                            config_entry_id=self._config_entry_id,
                        )

                    guard()
                    await self._async_supersede_preview()
                    if turn_on_kwargs is not None:
                        await self._async_turn_on(
                            effect_write_guard=None if isinstance(compiled, CompiledStaticRgb) else guard,
                            native_write_guard=guard if isinstance(compiled, CompiledStaticRgb) else native_write_guard,
                            source_colour=source_colour,
                            **turn_on_kwargs,
                        )
                    guard()
                    kwargs: dict[str, Any] = {
                        "config_entry_id": self._config_entry_id,
                        "updated_at": dt_util.utcnow().isoformat(),
                        "compiled": compiled,
                    }
                    if operation_id is not None:
                        kwargs["operation_id"] = operation_id
                    if diy_code is not None:
                        kwargs["diy_code"] = diy_code
                    if destination_consent is not None:
                        kwargs["destination_consent"] = destination_consent
                    if prepared_video is not None:
                        kwargs["prepared_video"] = prepared_video
                    return await self._effect_backend.engine.async_apply_saved(
                        self.coordinator,
                        current,
                        **kwargs,
                    )
        except (EffectNotFoundError, EffectVersionConflictError) as exc:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_effect",
                translation_placeholders={"effect": item.name},
            ) from exc
        except HomeAssistantError:
            raise
        except Exception as exc:
            _LOGGER.debug("Saved effect apply failed model=%s failure=%s", self.coordinator.model, _failure_origin(exc))
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="effect_apply_failed",
            ) from exc

    async def async_apply_custom_effect(
        self,
        effect: str | None = None,
        effect_id: str | None = None,
        diy_code: int | None = None,
        diy_destination: int | None = None,
        overwrite_confirmed: bool = False,
    ) -> dict[str, Any]:
        if self._platform_state is EntityPlatformState.REMOVED and self._effect_backend is not None:
            self._library_snapshot = self._effect_backend.application.library_snapshot()
        self._require_support(
            "apply_custom_effect",
            supported=self.coordinator.profile.supports_custom_effects
            or (self.coordinator.profile.supports_segments and self.coordinator.profile.supports_rgb),
        )
        if self._effect_backend is None or self._config_entry_id is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="effect_storage_unavailable",
            )
        if (effect is None) == (effect_id is None):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_custom_effect",
            )
        operation_id = uuid4()
        self._record_custom_effect_service(
            DiagnosticOutcome.STARTED,
            "apply_request_received",
            operation_id,
        )
        item: LibraryItem | None
        if effect is not None:
            key = normalise_effect_name(effect)
            item = next(
                (
                    candidate
                    for candidate in compatible_saved_effects(
                        self._library_snapshot.items,
                        self.coordinator.model,
                        profile=self.coordinator.profile,
                    )
                    if self._saved_effect_visible(candidate) and normalise_effect_name(candidate.name) == key
                ),
                None,
            )
        else:
            try:
                item = self._effect_backend.application.get_saved_effect(
                    str(UUID(effect_id or "")),
                )
            except ValueError, EffectNotFoundError:
                item = None
            if item is not None and not self._saved_effect_visible(item):
                item = None
        if item is None:
            self._record_custom_effect_service(
                DiagnosticOutcome.FAILED,
                "invalid_effect",
                operation_id,
            )
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_custom_effect",
            )
        try:
            if diy_destination is not None:
                if diy_code is not None and diy_code != diy_destination:
                    raise ServiceValidationError(
                        translation_domain=DOMAIN,
                        translation_key="invalid_custom_effect",
                    )
                diy_code = diy_destination
            deployment = await self._async_apply_saved_item(
                item,
                operation_id=operation_id,
                diy_code=diy_code,
                overwrite_confirmed=overwrite_confirmed,
            )
        except Exception:
            self._record_custom_effect_service(
                DiagnosticOutcome.FAILED,
                "apply_failed",
                operation_id,
            )
            raise
        self._record_custom_effect_service(
            DiagnosticOutcome.SUCCEEDED,
            "apply_completed",
            operation_id,
        )
        return deployment.to_public_dict()

    def _record_custom_effect_service(
        self,
        outcome: DiagnosticOutcome,
        code: str,
        operation_id: UUID,
    ) -> None:
        diagnostics = getattr(self._effect_backend, "diagnostics", None) if self._effect_backend is not None else None
        if diagnostics is not None:
            diagnostics.record(
                DiagnosticStage.API_SERVICE,
                outcome,
                code,
                correlation_id=str(operation_id),
                config_entry_id=self._config_entry_id,
                operation_id=str(operation_id),
            )

    def _saved_effect(self, effect_name: str) -> LibraryItem | None:
        try:
            selected = resolve_effect_selector(
                self._selector_entries(profile=self.coordinator.native_presentation_profile), effect_name
            )
            return selected.item if selected is not None and selected.source == "saved" else None
        except EffectValidationError as exc:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_effect",
                translation_placeholders={"effect": effect_name},
            ) from exc

    async def _async_turn_on(
        self,
        *,
        clear_workspace_on_success: bool = False,
        prepared_effect: Callable[[], Awaitable[None]] | None = None,
        effect_write_guard: Callable[[], None] | None = None,
        native_write_guard: Callable[[], None] | None = None,
        source_colour: PreparedSourceColour | None = None,
        **kwargs: Any,
    ) -> None:
        self._validate_basic_request(kwargs)
        coordinator = self.coordinator
        source_colour = source_colour or self._prepare_source_colour_request(kwargs)
        write_guard = native_write_guard
        if ATTR_BRIGHTNESS in kwargs:
            pct = max(1, round(brightness_to_value((1, 100), kwargs[ATTR_BRIGHTNESS])))
            brightness_guard = await self._async_prepare_brightness_wire_guard(pct)

            def qualified_write_guard() -> None:
                if native_write_guard is not None:
                    native_write_guard()
                brightness_guard()

            write_guard = qualified_write_guard
        request = coordinator.control_write_request(identity_guard=write_guard, effect_guard=effect_write_guard)

        if ATTR_BRIGHTNESS in kwargs:
            declared = get_profile(coordinator.model)
            self._require_support(
                "brightness",
                supported=declared.supports_rgb
                or declared.can_read(ReadDomain.BRIGHTNESS)
                or "brightness" in (declared.command_operations or ()),
            )
        if effect_write_guard is not None:
            effect_write_guard()
        power_on = partial(
            request.send,
            build_power(True, coordinator.model),
        )
        try:
            with self._rollback() as checkpoint:
                if request.needs_power_on:
                    with request.track("is_on"):
                        await power_on()
                        await self._refresh_with_retry(
                            expected_on=True, retry_command=None if native_write_guard is not None else power_on
                        )
                if ATTR_BRIGHTNESS in kwargs:
                    request.phase = "brightness"
                    pct = max(1, round(brightness_to_value((1, 100), kwargs[ATTR_BRIGHTNESS])))

                    async def apply_brightness() -> None:
                        packet = build_brightness(pct, coordinator.model, profile=coordinator.profile)
                        await request.send(packet)

                    with request.track("brightness_pct"):
                        await apply_brightness()
                        await self._refresh_with_retry(
                            expected_brightness=pct,
                            retry_command=None if native_write_guard is not None else apply_brightness,
                        )
                if source_colour is not None:
                    request.phase = "source colour"
                    checkpoint()
                    await source_colour.apply(coordinator, request.before_write)
                if ATTR_RGB_COLOR in kwargs and source_colour is None:
                    request.phase = "RGB colour"
                    self._require_support(
                        "RGB colour",
                        supported=ColorMode.RGB in self.supported_color_modes,
                    )
                    r, g, b = kwargs[ATTR_RGB_COLOR]
                    packet = build_color_rgb(
                        r,
                        g,
                        b,
                        coordinator.model,
                        profile=coordinator.profile,
                    )
                    checkpoint()
                    with request.track("rgb_color"):
                        leaving_kelvin = (
                            coordinator._pending_kelvin_exit
                            or coordinator.color_temp_kelvin is not None
                            or any(intent is not None and intent > 0 for intent in coordinator.segment_kelvin)
                        )
                        verify_kelvin_exit = (
                            leaving_kelvin
                            and coordinator.profile.kelvin_readback_ignores_segment_rgb
                            and coordinator.profile.static_readback_kelvin
                            and coordinator.profile.static_readback_zero_kelvin_is_rgb
                            and coordinator.profile.can_read(ReadDomain.SEGMENTS)
                            and bool(coordinator.profile.read_domains & {ReadDomain.COLOUR_MODE, ReadDomain.MODE})
                        )
                        if verify_kelvin_exit:
                            coordinator._pending_kelvin_exit = True
                        self._attr_color_mode = ColorMode.RGB
                        await request.send(packet)
                        if coordinator.profile.static_readback_echoes_color:
                            await self._refresh_with_retry(
                                expected_rgb_color=(r, g, b),
                                retry_command=partial(request.send, packet),
                            )
                        elif verify_kelvin_exit:
                            mode_confirmed = (
                                await coordinator.refresh_state(
                                    RefreshRequest(
                                        zero_kelvin=True,
                                        query_native_settings=False,
                                        query_segments=False,
                                        required_domains=coordinator.profile.read_domains
                                        & {ReadDomain.COLOUR_MODE, ReadDomain.MODE},
                                    )
                                )
                                is True
                            )
                            segments_confirmed = await coordinator.async_refresh_segments()
                            if (
                                not mode_confirmed
                                or not segments_confirmed
                                or coordinator.segment_colors != [(r, g, b)] * coordinator.profile.segment_count
                            ):
                                raise RuntimeError(f"Failed to confirm static RGB for {coordinator.model}")
                            coordinator._pending_kelvin_exit = False
                        elif coordinator.profile.rgb_verification_reads_segments and coordinator.profile.can_read(
                            ReadDomain.SEGMENTS
                        ):
                            confirmed = await coordinator.async_observe_effect(
                                {
                                    "color_mode": ParsedMode.COLOUR,
                                    "segment_colors": [(r, g, b)] * coordinator.profile.segment_count,
                                }
                            )
                            if confirmed is not True:
                                raise RuntimeError(f"Failed to confirm static RGB for {coordinator.model}")
                if ATTR_COLOR_TEMP_KELVIN in kwargs and source_colour is None:
                    request.phase = "colour temperature"
                    self._require_support(
                        "colour temperature",
                        supported=coordinator.profile.supports_color_temperature,
                    )
                    kelvin = normalize_kelvin(kwargs[ATTR_COLOR_TEMP_KELVIN], coordinator.profile)
                    _LOGGER.debug(
                        "Kelvin request model=%s requested=%s sent=%s",
                        coordinator.model,
                        kwargs[ATTR_COLOR_TEMP_KELVIN],
                        kelvin,
                    )
                    packet = build_color_temp(kelvin, coordinator.model, profile=coordinator.profile)
                    checkpoint()
                    with request.track("color_temp_kelvin"):
                        self._attr_color_mode = ColorMode.COLOR_TEMP
                        if coordinator.profile.supports_segments and (
                            coordinator.profile.kelvin_verification_reads_colour_mode
                            and not coordinator.profile.static_readback_kelvin
                            or coordinator.profile.kelvin_readback_ignores_segment_rgb
                            and coordinator.profile.can_read(ReadDomain.SEGMENTS)
                        ):
                            await coordinator.async_set_segment_kelvin(
                                packet,
                                requested_kelvin=kwargs[ATTR_COLOR_TEMP_KELVIN],
                                write_guard=request.before_write,
                                on_write=request.on_write,
                            )
                        else:
                            await request.send(packet)
                            if coordinator.profile.static_readback_kelvin:
                                await self._refresh_with_retry(
                                    expected_color_temp_kelvin=kelvin,
                                    retry_command=partial(request.send, packet),
                                )
                if prepared_effect is not None:
                    request.phase = "effect"
                    await prepared_effect()
        except asyncio.CancelledError:
            if request.has_attempted_writes:
                self._mark_interrupted_request(request)
            raise
        except Exception as err:
            if not request.has_attempted_writes:
                raise
            self._mark_interrupted_request(request)
            await request.reconcile()
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="partial_command") from err
        request.complete(colour_requested=ATTR_RGB_COLOR in kwargs or ATTR_COLOR_TEMP_KELVIN in kwargs)
        if clear_workspace_on_success:
            self._clear_active_workspace()
        self._notify_state_changed()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._pending_turn_on = None
        await self._async_latest(self._async_handle_turn_off, "power")

    async def _async_handle_turn_off(self) -> None:
        clear_workspace = self._matching_active_workspace() is not None
        await self._async_supersede_preview()
        async with async_control_intent(
            self.coordinator,
            ControlIntent.USER,
        ):
            await self._async_turn_off(clear_workspace_on_success=clear_workspace)

    async def _async_turn_off(self, *, clear_workspace_on_success: bool = False) -> None:
        power_off = partial(
            self.coordinator.send_command,
            build_power(False, self.coordinator.model),
        )
        with self._rollback():
            await power_off()
            await self._refresh_with_retry(expected_on=False, retry_command=power_off)
        if clear_workspace_on_success:
            self._clear_active_workspace()
        self._notify_state_changed()
