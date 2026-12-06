"""Diagnostics: the entry plus the device's identity, what its rules gave and per-field state, address redacted."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import GoveeConfigEntry

REDACT_KEYS = {"address", "unique_id"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: GoveeConfigEntry) -> dict[str, Any]:
    """Also for an entry that is not set up, which is when its setup reason matters most."""
    summary = {
        "entry_id": entry.entry_id,
        "unique_id": entry.unique_id,
        "data": dict(entry.data),
        "options": dict(entry.options),
        "state": entry.state.value,
        "reason": entry.reason,
    }
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        return async_redact_data({"entry": summary, "coordinator": None}, REDACT_KEYS)
    device = coordinator.device
    try:
        resolution = device.identity.resolution
        waiting = {key: value for rule, value in resolution.pending for key in rule.otherwise}
        rules = {
            key: f"waiting for its {waiting[key].described}" if key in waiting else repr(getattr(resolution.known, key))
            for rule in coordinator.model.rules
            for key in rule.otherwise
        }
    except ValueError as err:  # two protocol IDs at once
        rules = {"unresolved": str(err)}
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
            "entry": summary,
            "coordinator": {
                "address": coordinator.address,
                "model": coordinator.model.sku,
                "protocol_ids": sorted(device.identity.protocol_ids),
                "firmware": device.identity.firmware,
                "hardware": device.identity.hardware,
                "wifi_firmware": device.identity.wifi_firmware,
                "wifi_hardware": device.identity.wifi_hardware,
                "missing": device.identity.missing,
                "experimental": coordinator.experimental,
                "rule_outcomes": rules,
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
