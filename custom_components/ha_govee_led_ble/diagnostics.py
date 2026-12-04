"""Diagnostics: the entry plus the device's identity and per-field state, with the address redacted."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import GoveeConfigEntry

REDACT_KEYS = {"address", "unique_id"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: GoveeConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    device = coordinator.device
    fields = {
        str(key): {
            "observed": item.observed,
            "requested": item.requested,
            "confirmed": item.confirmed,
        }
        for key, item in sorted(device.state.fields.items(), key=lambda pair: str(pair[0]))
    }
    return async_redact_data(
        {
            "entry": {
                "entry_id": entry.entry_id,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            "coordinator": {
                "address": coordinator.address,
                "model": coordinator.model.sku,
                "protocol_ids": sorted(device.identity.protocol_ids),
                "firmware": device.identity.firmware,
                "hardware": device.identity.hardware,
                "connected": device.link.connected,
                "hold": device.link.hold,
                "available": coordinator.available,
                "effect_categories": sorted(coordinator.effect_categories),
                "baseline_known": device.state.baseline is not None,
                "fields": fields,
            },
        },
        REDACT_KEYS,
    )
