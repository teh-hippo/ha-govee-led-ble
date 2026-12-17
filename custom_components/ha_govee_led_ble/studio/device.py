"""Device payloads and confirmed effect labels for Studio and the light."""

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry

from ..const import CONF_SHOW_EXPERIMENTAL_FEEDBACK, EFFECT_CATEGORIES, EFFECT_CUSTOM
from ..effects.compiler import content_route, reported_signatures
from ..effects.content import Item
from ..models.vocab import Start
from ..storage import Document
from . import projection as model_studio
from .live import Live
from .recovery import Session
from .saved import ACTIVATION_MATCH, SavedEffects, SourceKind

_MODE_FIELDS = 2
_RGB_CHANNELS = 3
_PUBLIC = (
    *("operation_id", "config_entry_id", "diy_code", "content_kind", "target_mode", "target_effect", "phase"),
    *("updated_at", "item_id", "item_version", "source_kind", "selector_label", "source_origin_kind"),
    *("source_origin_id", "source_content_hash", "error_code", "progress_current", "progress_total"),
    *("verification_confidence", "evidence_codes"),
)
_ACTIVE_HINT_KEYS = ("source_kind", "content_hash", "observable_signature", "confidence", "item_id", "item_version")


def _public_active_state(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    hint = raw.get("active_effect")
    public_hint = {key: hint[key] for key in _ACTIVE_HINT_KEYS if key in hint} if isinstance(hint, Mapping) else None
    out: dict[str, Any] = {"active_effect": public_hint}
    if "mode" in raw:
        out["mode"] = raw["mode"]
    if "diy_code" in raw:
        out["diy_code"] = raw["diy_code"]
    return out


def public_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record.get(key) for key in _PUBLIC}


def source(item: Item, kind: SourceKind) -> dict[str, Any]:
    """Deployment attribution: a saved item, or a detached snapshot of authored content."""
    saved = kind == SourceKind.SAVED_EFFECT
    return {
        "source_kind": kind,
        "selector_label": item.name,
        "source_origin_kind": item.origin["kind"],
        "source_origin_id": item.origin["source_id"],
        "source_content_hash": item.content_hash,
        "item_id": item.id if saved else None,
        "item_version": item.version if saved else None,
    }


class DeviceView:
    def __init__(self, saved: SavedEffects, cache: Document, live: Live) -> None:
        self.saved = saved
        self.cache = cache
        self.live = live

    def device_state_payload(self, entry: ConfigEntry, can_control: bool) -> dict[str, Any]:
        model = entry.runtime_data.resolved
        retained_music_edit = None
        mode = entry.runtime_data.device.state.value("mode")
        if isinstance(mode, tuple) and len(mode) == _MODE_FIELDS and mode[0] == "music" and model.music is not None:
            music = next((item for item in model.music.modes if item.code == mode[1]), None)
            if (
                music is not None
                and (retained := self.live.retained_music.get((entry.entry_id, music.slug))) is not None
            ):
                retained_music_edit = self.live.retained_music_edit(music.slug, retained)
        active = _public_active_state(self.cache.data["devices"].get(entry.entry_id))
        if (
            active
            and (hint := active["active_effect"])
            and hint.get("source_kind") == SourceKind.SAVED_EFFECT
            and (not isinstance(mode, tuple) or self.current_effect(entry, mode) != hint.get("item_id"))
        ):
            hint["confidence"] = "unknown"
        return {
            "config_entry_id": entry.entry_id,
            "can_control": can_control,
            "segment_count": model.segments,
            "light_count": model.lights,
            "active_state": active,
            "effect_compatibilities": self.saved.compatibilities(entry),
            "retained_music_edit": retained_music_edit,
        }

    def device_payload(self, entry: ConfigEntry, light: str | None, can_control: bool) -> dict[str, Any]:
        coordinator = entry.runtime_data
        model = coordinator.resolved
        catalogue = model_studio.catalogue(model)
        identity = coordinator.device.identity
        return {
            "display_name": entry.title,
            "model": model.sku,
            "light_entity_id": light,
            "confirmation_issue": model.confirmation_issue,
            "support_quality": "experimental" if coordinator.experimental else "supported",
            "effect_categories": [c for c in EFFECT_CATEGORIES if c in coordinator.effect_categories],
            "show_experimental_feedback": entry.options.get(CONF_SHOW_EXPERIMENTAL_FEEDBACK, True),
            "hw_version": identity.hardware,
            "fw_version": identity.firmware,
            "wifi_fw_version": identity.wifi_firmware,
            "wifi_hw_version": identity.wifi_hardware,
            "live_restore": coordinator.resolved.restorable,
            "catalogue": catalogue,
            **self.device_state_payload(entry, can_control),
        }

    def current_effect(self, entry: ConfigEntry, mode: tuple[str, int | None]) -> str | None:
        """Return a confirmed saved ID or Custom when only the uploaded effect is recognisable."""
        owner = entry.runtime_data.device.commands.owner
        signatures = reported_signatures(entry.runtime_data.resolved, mode)
        if isinstance(owner, Session):
            return EFFECT_CUSTOM if not owner.closed and owner.confirmed_signature in signatures else None
        device = self.cache.data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        if active.get("confidence") != ACTIVATION_MATCH:
            return None
        if mode[0] != "static" and "static_rgb" in active:
            return None
        if active.get("observable_signature") not in signatures:
            return None
        expected = active.get("static_rgb")
        if isinstance(expected, list):
            state = entry.runtime_data.device.state
            fields = [state.fields.get(("colour", n)) for n in range(1, len(expected) + 1)]
            observed = [item.observed if item is not None else None for item in fields]
            if all(isinstance(colour, tuple) and len(colour) == _RGB_CHANNELS for colour in observed) and any(
                colour is not None and tuple(colour) != observed[index] for index, colour in enumerate(expected)
            ):
                return None
        if active.get("source_kind") == SourceKind.SNAPSHOT:
            return EFFECT_CUSTOM
        if active.get("source_kind") != SourceKind.SAVED_EFFECT:
            return None
        stored = self.saved.matching_item(active)
        if stored is None:
            return None
        route = content_route(entry.runtime_data.resolved, stored["content"])
        if route is not None and route.destination_range is not None:
            return EFFECT_CUSTOM
        if entry.runtime_data.effect_confirmation != entry.runtime_data.effect_context:
            return EFFECT_CUSTOM if route is not None and mode[0] == Start.SCENE else None
        return active.get("item_id")
