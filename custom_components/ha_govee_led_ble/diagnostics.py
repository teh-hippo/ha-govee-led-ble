"""Diagnostics: the entry, device identity, resolved features and per-field state, address redacted."""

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
    selection = None
    try:
        selection = device.identity.selection
        resolved = device.identity.current
        features = {
            "capabilities": sorted(resolved.capabilities),
            "controls": sorted(resolved.controls),
            "editors": [design.editor.name for design in resolved.designs],
            "reports": [report.name for report in resolved.reports],
        }
        baseline_known: bool | None = device.state.baseline is not None
    except ValueError as err:  # two protocol IDs at once: the baseline's shape is unknown too
        features, baseline_known = {"unresolved": [str(err)]}, None
    try:
        effect_categories: list[str] | None = sorted(coordinator.effect_categories)
    except RuntimeError:
        effect_categories = None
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
                "queried_protocol_id": device.identity.queried_protocol_id,
                "selected_protocol_id": selection.reported if selection else None,
                "effective_protocol_id": selection.effective if selection else None,
                "advertised_protocols": device.advertised_protocols,
                "connection_evidence": device.connection_evidence(),
                "unexpected": [
                    {"message": found.message, "reason": found.reason, "count": seen.count}
                    for found, seen in device.unexpected.seen.items()
                ],
                "runtime_trace": device.link.trace.snapshot(),
                "firmware": device.identity.firmware,
                "hardware": device.identity.hardware,
                "wifi_firmware": device.identity.wifi_firmware,
                "wifi_hardware": device.identity.wifi_hardware,
                "missing": device.identity.missing,
                "unlisted_protocol_id": coordinator.unlisted_protocol_id,
                "features": features,
                "connected": device.link.connected,
                "hold": device.link.hold,
                "available": coordinator.available,
                "effect_categories": effect_categories,
                "baseline_known": baseline_known,
                "fields": fields,
            },
        },
        REDACT_KEYS,
    )
