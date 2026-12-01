"""Control helpers for the Govee BLE light."""

from collections.abc import Awaitable, Callable
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, Any

from homeassistant.components.light import ColorMode
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import VolDictType

from .const import DOMAIN
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator import GoveeBLECoordinator
from .coordinator_segments import SegmentPaintRequest
from .dreamview_services import async_register_dreamview_services
from .generated_protocol_adapter import StripCalibrationRequest
from .govee_encryption import GoveeCryptoError
from .installation_controls import (
    async_read_installation_controls,
    async_set_installation_direction,
    installation_direction_value,
)
from .light_commands import (
    build_segment_brightness_packets,
    build_segment_kelvin_packets,
    build_segment_paint,
    scale_segment_groups,
)
from .light_service_dispatch import register_device_light_service
from .native_profile_controls import apply_active_video_mode
from .schema_compat import vol

__all__ = ("apply_active_video_mode", "async_register_light_services")


def _segment(value: int | str) -> int:
    """Keep integer-string service inputs without truncating fractional indices."""
    try:
        if isinstance(value, str):
            value = int(value)
        if type(value) is not int or not 1 <= value <= 32:
            raise ValueError("segment indices must be integers from 1 to 32")
    except (TypeError, ValueError) as err:
        raise vol.Invalid(str(err)) from err
    return value


def _rgb_scale(value: int | str) -> int:
    """Accept whole percentages without treating boolean flags as numbers."""
    try:
        if isinstance(value, str):
            value = int(value)
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError("RGB scale must be an integer from 0 to 100")
    except (TypeError, ValueError) as err:
        raise vol.Invalid(str(err)) from err
    return value


def _positive_integer(value: int | str) -> int:
    try:
        if isinstance(value, str):
            value = int(value)
        if type(value) is not int or value < 1:
            raise ValueError("value must be a positive integer")
    except (TypeError, ValueError) as err:
        raise vol.Invalid(str(err)) from err
    return value


_PERCENTAGE = vol.All(vol.Coerce(int), vol.Range(min=0, max=100))
_SEGMENTS = vol.All([_segment], vol.Length(min=1))
_RGB = vol.All(vol.ExactSequence((cv.byte, cv.byte, cv.byte)), vol.Coerce(tuple))
_PAINT_SEGMENTS_SCHEMA: VolDictType = {
    vol.Optional("rgb_scale", default=100): _rgb_scale,
    vol.Required("groups"): vol.All(
        [
            {
                vol.Required("segments"): _SEGMENTS,
                vol.Required("rgb_color"): _RGB,
            }
        ],
        vol.Length(min=1),
    ),
}
_SET_SEGMENT_COLOR_SCHEMA: VolDictType = {
    vol.Required("segments"): _SEGMENTS,
    vol.Required("color"): _RGB,
}
_SET_SEGMENT_BRIGHTNESS_SCHEMA: VolDictType = {
    vol.Required("segments"): _SEGMENTS,
    vol.Required("brightness"): _PERCENTAGE,
}
_SET_SEGMENT_COLOR_TEMP_SCHEMA: VolDictType = {
    vol.Required("segments"): _SEGMENTS,
    vol.Required("color_temp_kelvin"): vol.All(vol.NotIn([True, False]), vol.Any(str, int), cv.positive_int),
}


def async_register_light_services(hass: HomeAssistant) -> None:
    """Register light entity services before config entries are loaded."""
    register_device_light_service(
        hass,
        DOMAIN,
        "set_installation_direction",
        entity_domain=Platform.LIGHT,
        func=async_set_installation_direction,
        schema={vol.Required("value"): installation_direction_value},
    )
    register_device_light_service(
        hass,
        DOMAIN,
        "read_installation_controls",
        entity_domain=Platform.LIGHT,
        func=async_read_installation_controls,
        schema={},
        supports_response=SupportsResponse.ONLY,
    )
    async_register_dreamview_services(hass)
    for name, schema, method in (
        (
            "calibrate_strip",
            {
                vol.Required("length_metres"): _positive_integer,
                vol.Optional("final_ic_count"): _positive_integer,
            },
            "async_calibrate_strip",
        ),
        ("swap_light_bars", {}, "async_swap_light_bars"),
        ("paint_segments", _PAINT_SEGMENTS_SCHEMA, "async_paint_segments"),
        ("set_segment_color", _SET_SEGMENT_COLOR_SCHEMA, "async_set_segment_color"),
        ("set_segment_color_temp", _SET_SEGMENT_COLOR_TEMP_SCHEMA, "async_set_segment_color_temp"),
        (
            "set_segment_brightness",
            _SET_SEGMENT_BRIGHTNESS_SCHEMA,
            "async_set_segment_brightness",
        ),
    ):
        register_device_light_service(
            hass,
            DOMAIN,
            name,
            entity_domain=Platform.LIGHT,
            func=method,
            schema=schema,
        )


class _GoveeLightOwner:
    """Typed surface the service mixin relies on from ``GoveeBLELight``."""

    coordinator: GoveeBLECoordinator
    _attr_color_mode: ColorMode | None

    if TYPE_CHECKING:

        def _rollback(self) -> AbstractContextManager[Callable[[], None]]: ...

        async def _refresh_with_retry(
            self,
            *,
            expected_on: bool | None = None,
            expected_brightness: int | None = None,
            expected_video_mode: str | None = None,
            expected_video_full_screen: bool | None = None,
            expected_video_saturation: int | None = None,
            expected_video_sound_effects: bool | None = None,
            expected_video_sound_effects_softness: int | None = None,
            retry_command: Callable[[], Awaitable[None]] | None = None,
        ) -> None: ...

        def _notify_state_changed(self) -> None: ...

        async def _async_supersede_preview(self) -> None: ...

        def _require_support(self, service: str, *, supported: bool) -> None: ...


class _GoveeLightServicesMixin(_GoveeLightOwner):
    """Entity-service methods for the Govee BLE light."""

    async def async_calibrate_strip(self, length_metres: int, final_ic_count: int | None = None) -> None:
        request = StripCalibrationRequest(length_metres, final_ic_count)
        self._require_support("calibrate_strip", supported=bool(self.coordinator.profile.strip_length_metres))
        try:
            request.expected_ic_count(self.coordinator.profile)
        except ValueError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_control_request"
            ) from error
        try:
            await self.coordinator.async_calibrate_strip(request)
        except HomeAssistantError:
            raise
        except Exception as error:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from error
        self._notify_state_changed()

    async def async_swap_light_bars(self) -> None:
        from .generated_protocol_adapter import build_swap_bars

        self._require_support(
            "swap_light_bars",
            supported=(
                self.coordinator.profile.setting_grammar_has("paired_bar_settings")
                and self.coordinator.profile.command_operation_supported("swap_bars")
            ),
        )
        try:
            build_swap_bars(self.coordinator.profile)
            await self._async_supersede_preview()
            await self.coordinator.async_swap_bars()
        except HomeAssistantError:
            raise
        except Exception as error:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from error
        self._notify_state_changed()

    async def async_paint_segments(self, groups: list[dict[str, Any]], rgb_scale: int = 100) -> None:
        try:
            resolved = scale_segment_groups(((group["segments"], group["rgb_color"]) for group in groups), rgb_scale)
            with self.coordinator._reserve_geometry_read():
                async with self.coordinator.async_mask_transaction():
                    guard = None
                    if self.coordinator.identity_gated_controls:
                        build_segment_paint(
                            resolved, self.coordinator.model, profile=self.coordinator.native_presentation_profile
                        )
                        guard = await self.coordinator.async_prepare_identity_gated_control()
                    self._require_support(
                        "paint_segments",
                        supported=self.coordinator.profile.supports_segments and self.coordinator.profile.supports_rgb,
                    )
                    build_segment_paint(resolved, self.coordinator.model, profile=self.coordinator.profile)
                    request = SegmentPaintRequest(tuple(resolved), preserve_power=rgb_scale == 0, write_guard=guard)
                    request.validate(self.coordinator.profile)
                    await self._async_supersede_preview()
                    if guard is not None:
                        guard()
                    async with async_control_intent(self.coordinator, ControlIntent.USER):
                        await self.coordinator.async_paint_segments(request)
        except GoveeCryptoError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from err
        except (KeyError, TypeError, ValueError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_segments",
            ) from err
        except HomeAssistantError:
            raise
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_command_failed",
            ) from err

    async def async_set_segment_color(self, segments: list[int], color: tuple[int, int, int]) -> None:
        group: dict[str, Any] = {"segments": segments, "rgb_color": color}
        await self.async_paint_segments([group])

    async def async_set_segment_color_temp(self, segments: list[int], color_temp_kelvin: int) -> None:
        with self.coordinator._reserve_geometry_read():
            async with self.coordinator.async_mask_transaction():
                await self._async_set_segment_color_temp(segments, color_temp_kelvin)

    async def _async_set_segment_color_temp(self, segments: list[int], color_temp_kelvin: int) -> None:
        """Verify settled rendering without claiming per-segment Kelvin readback."""
        c = self.coordinator
        self._require_support(
            "set_segment_color_temp",
            supported=(
                c.profile.supports_segments
                and c.profile.supports_color_temperature
                and c.profile.supports_segment_color_temperature
            ),
        )
        low, high = c.profile.min_color_temp_kelvin, c.profile.max_color_temp_kelvin
        if not low <= color_temp_kelvin <= high:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="kelvin_out_of_range",
                translation_placeholders={"minimum": str(low), "maximum": str(high)},
            )
        try:
            segments = list(segments)
            packets = build_segment_kelvin_packets(segments, color_temp_kelvin, c.model, profile=c.profile)
            await self._async_supersede_preview()
            async with async_control_intent(c, ControlIntent.USER):
                try:
                    for packet in packets:
                        await c.async_set_segment_kelvin(packet, requested_kelvin=color_temp_kelvin)
                finally:
                    self._notify_state_changed()
        except GoveeCryptoError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from err
        except (TypeError, ValueError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_segments",
            ) from err
        except HomeAssistantError:
            raise
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_command_failed",
            ) from err

    async def async_set_segment_brightness(self, segments: list[int], brightness: int) -> None:
        with self.coordinator._reserve_geometry_read():
            async with self.coordinator.async_mask_transaction():
                guard = None
                if self.coordinator.identity_gated_controls:
                    try:
                        build_segment_brightness_packets(
                            segments,
                            brightness,
                            self.coordinator.model,
                            profile=self.coordinator.native_presentation_profile,
                        )
                    except (TypeError, ValueError) as err:
                        raise ServiceValidationError(
                            translation_domain=DOMAIN, translation_key="invalid_segments"
                        ) from err
                    guard = await self.coordinator.async_prepare_identity_gated_control()
                await self._async_set_segment_brightness(segments, brightness, write_guard=guard)

    async def _async_set_segment_brightness(
        self, segments: list[int], brightness: int, *, write_guard: Callable[[], None] | None = None
    ) -> None:
        self._require_support(
            "set_segment_brightness",
            supported=(
                self.coordinator.profile.supports_segments and self.coordinator.profile.supports_segment_brightness
            ),
        )
        try:
            segments = list(segments)
            build_segment_brightness_packets(
                segments, brightness, self.coordinator.model, profile=self.coordinator.profile
            )
            if write_guard is not None:
                write_guard()
            await self._async_supersede_preview()
            if write_guard is not None:
                write_guard()
            async with async_control_intent(self.coordinator, ControlIntent.USER):
                await self.coordinator.async_set_segment_brightness(
                    segments, brightness, **({"write_guard": write_guard} if write_guard is not None else {})
                )
                self._notify_state_changed()
        except GoveeCryptoError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="device_command_failed") from err
        except (TypeError, ValueError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_segments",
            ) from err
        except HomeAssistantError:
            raise
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_command_failed",
            ) from err
