"""Light entity services, registered once for the domain."""

from typing import Any

import probatio as vol
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service

from .const import DOMAIN


def _whole(low: int, high: int | None) -> Any:
    """An integer (or integer string) in range; floats and booleans are refused."""

    def validate(value: object) -> int:
        try:
            number = int(value) if isinstance(value, str) else value
        except ValueError as err:
            raise vol.Invalid("expected a whole number") from err
        if type(number) is not int or number < low or high is not None and number > high:
            raise vol.Invalid(f"expected a whole number from {low}" + (f" to {high}" if high is not None else ""))
        return number

    return validate


_SEGMENTS = vol.All([_whole(1, 32)], vol.Length(min=1))
_RGB = vol.All(vol.ExactSequence((cv.byte, cv.byte, cv.byte)), vol.Coerce(tuple))

_SERVICES: dict[str, dict[Any, Any]] = {
    "paint_segments": {
        vol.Optional("rgb_scale", default=100): _whole(0, 100),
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
        vol.Required("brightness"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    },
}


@callback
def async_register_services(hass: HomeAssistant) -> None:
    for name, schema in _SERVICES.items():
        service.async_register_platform_entity_service(
            hass, DOMAIN, name, entity_domain=Platform.LIGHT, schema=schema, func=f"async_{name}"
        )
