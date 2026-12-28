"""Light entity services, registered once for the domain."""

import asyncio
from typing import Any

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service

from .const import DOMAIN
from .protocol.converters import PERCENT_MAX


def _whole(low: int, high: int | None) -> Any:
    """An integer (or integer string) in range; floats and booleans are refused."""

    def validate(value: object) -> int:
        try:
            number = int(value) if isinstance(value, str) else value
        except ValueError as err:
            raise vol.Invalid("expected a whole number") from err
        if type(number) is not int or number < low or (high is not None and number > high):
            raise vol.Invalid(f"expected a whole number from {low}" + (f" to {high}" if high is not None else ""))
        return number

    return validate


def _strict_bool(value: object) -> bool:
    if type(value) is not bool:
        raise vol.Invalid("expected true or false")
    return value


_SEGMENTS = vol.All([_whole(1, 32)], vol.Length(min=1))
_RGB = vol.All(vol.ExactSequence((cv.byte, cv.byte, cv.byte)), vol.Coerce(tuple))

_SERVICES: dict[str, dict[Any, Any]] = {
    "swap_light_bars": {},
    "set_logo": {
        vol.Inclusive("color", "custom"): vol.All(vol.ExactSequence((_whole(0, 255),) * 3), vol.Coerce(tuple)),
        vol.Inclusive("brightness", "custom"): _whole(1, PERCENT_MAX),
    },
    "start_game": {
        vol.Required("game"): cv.string,
        vol.Optional("sensitivity"): _whole(0, PERCENT_MAX),
        vol.Optional("level"): _whole(0, None),
        vol.Optional("display"): cv.string,
        vol.Optional("difficulty"): cv.string,
    },
    "start_breathing": {
        vol.Required("programme"): vol.In(["relaxing", "balance", "focus", "quick"]),
        vol.Optional("inhale_color"): _RGB,
        vol.Optional("hold_color"): _RGB,
        vol.Optional("exhale_color"): _RGB,
        vol.Optional("second_hold_color"): _RGB,
        vol.Optional("duration"): _whole(1, 60),
        vol.Optional("brightness"): _whole(20, PERCENT_MAX),
        vol.Optional("light_off"): _strict_bool,
    },
    "start_game_round": {},
    "stop_game_round": {},
    "paint_segments": {
        vol.Optional("rgb_scale", default=PERCENT_MAX): _whole(0, PERCENT_MAX),
        vol.Required("groups"): vol.All(
            [{vol.Required("segments"): _SEGMENTS, vol.Required("rgb_color"): _RGB}], vol.Length(min=1)
        ),
    },
    "set_segment_color": {vol.Required("segments"): _SEGMENTS, vol.Required("color"): _RGB},
    "set_segment_color_temp": {
        vol.Required("segments"): _SEGMENTS,
        vol.Required("color_temp_kelvin"): vol.All(vol.NotIn([True, False]), vol.Any(str, int), cv.positive_int),
    },
    "set_segment_brightness": {
        vol.Required("segments"): _SEGMENTS,
        vol.Optional("brightness", default=PERCENT_MAX): vol.All(vol.Coerce(int), vol.Range(min=0, max=PERCENT_MAX)),
    },
    "set_dreamview_switch": {vol.Required("enabled"): _strict_bool},
    "set_dreamview_saturation": {vol.Required("saturation"): _whole(0, PERCENT_MAX)},
    "set_dreamview_video_settings": {
        vol.Required("apply_area"): vol.In(["all", "part"]),
        vol.Required("content_mode"): vol.In(["game", "movie"]),
    },
    "set_dreamview_sound_effects": {
        vol.Required("enabled"): _strict_bool,
        vol.Required("softness"): _whole(0, PERCENT_MAX),
    },
    "set_dreamview_same_brightness": {vol.Required("enabled"): _strict_bool},
    "set_dreamview_member_brightness": {
        vol.Required("index"): _whole(0, 255),
        vol.Required("level"): _whole(0, PERCENT_MAX),
    },
    "set_dreamview_member_connect": {vol.Required("index"): _whole(0, 255), vol.Required("connected"): _strict_bool},
}


_APPLY_CUSTOM_EFFECT_NAME = "apply_custom_effect"


def _device_service(func: str) -> Any:
    """Each light service acts on the whole device: once per device, through its main light, however many of its
    lights the call targets. A response is keyed by the main light."""

    async def dispatch(entities: list[Any], call: ServiceCall) -> dict[str, Any] | None:
        owners = list({id(owner): owner for e in entities if (owner := getattr(e, "device_light", e))}.values())

        async def run(owner: Any) -> Any:
            if func == "async_apply_custom_effect" and call.context.user_id is not None:
                user = await owner.hass.auth.async_get_user(call.context.user_id)
                if (
                    user is not None
                    and not user.is_admin
                    and not user.permissions.check_entity(owner.entity_id, POLICY_CONTROL)
                ):
                    raise Unauthorized(
                        context=call.context,
                        user_id=call.context.user_id,
                        entity_id=owner.entity_id,
                        permission=POLICY_CONTROL,
                    )
            owner.async_set_context(call.context)
            return await owner.async_request_call(getattr(owner, func)(**call.data))

        results = await asyncio.gather(*(run(owner) for owner in owners))
        if not call.return_response:
            return None
        return {owner.entity_id: result for owner, result in zip(owners, results, strict=True)}

    return dispatch


def _register(hass: HomeAssistant, name: str, schema: dict[Any, Any], **kwargs: Any) -> None:
    service.async_register_batched_platform_entity_service(
        hass,
        DOMAIN,
        name,
        entity_domain=Platform.LIGHT,
        schema=schema,
        func=_device_service(f"async_{name}"),
        **kwargs,
    )


@callback
def async_register_services(hass: HomeAssistant) -> None:
    _register(hass, "get_lamp_presets", {}, supports_response=SupportsResponse.ONLY)
    _register(
        hass,
        "edit_lamp_presets",
        {
            vol.Exclusive("rgb_color", "edit"): _RGB,
            vol.Exclusive("color_temp_kelvin", "edit"): _whole(1, None),
            vol.Exclusive("segment_colors", "edit"): vol.All([_RGB], vol.Length(min=1)),
            vol.Exclusive("scene", "edit"): cv.string,
            vol.Exclusive("order", "edit"): vol.All([_whole(1, None)], vol.Length(min=1)),
            vol.Exclusive("remove", "edit"): _whole(1, None),
        },
        supports_response=SupportsResponse.OPTIONAL,
    )
    for name, schema in _SERVICES.items():
        _register(hass, name, schema)


_APPLY_CUSTOM_EFFECT: dict[Any, Any] = {
    vol.Exclusive("effect", "effect_reference"): cv.string,
    vol.Exclusive("effect_id", "effect_reference"): cv.string,
    vol.Optional("diy_code"): _whole(0, 0xFFFF),
    vol.Optional("diy_destination"): _whole(0, 0xFFFF),
    vol.Optional("overwrite_confirmed"): bool,  # accepted for existing automations; it changes nothing
}


@callback
def async_register_studio_services(hass: HomeAssistant) -> None:
    """Registered only when Effect Studio storage loaded."""
    _register(hass, _APPLY_CUSTOM_EFFECT_NAME, _APPLY_CUSTOM_EFFECT, supports_response=SupportsResponse.OPTIONAL)
