"""Device payloads and confirmed effect labels for Studio and the light."""

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry

from ..const import EFFECT_CATEGORIES, EFFECT_CUSTOM
from ..effects.compiler import content_route, reported_signatures
from ..effects.content import Item
from ..models.vocab import Start
from ..runtime.state import DeviceState
from ..runtime.status import is_static_mode
from ..storage import Document
from . import projection as model_studio
from .live import Live
from .recovery import Session, observed_scene_assignments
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


def _colours(saved: list[Any]) -> tuple[Any, ...]:
    return tuple(tuple(part) if isinstance(part, list) else part for part in saved)


def _observed_colours(state: DeviceState, segment: int) -> object:
    """All three colours of a bulb where they differ, otherwise its one colour."""
    for key in ("gradient", "colour"):
        item = state.fields.get((key, segment))
        if item is not None and item.observed is not None:
            return item.observed
    return None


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
            "scene_groups": model_studio.scene_groups(model),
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
            "effect_categories": [c for c in EFFECT_CATEGORIES if c in coordinator.effect_categories],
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
        coordinator = entry.runtime_data
        owner = coordinator.device.commands.owner
        state = coordinator.device.state
        signatures = reported_signatures(
            coordinator.resolved, mode, scene_assignments=observed_scene_assignments(state, mode)
        )
        if isinstance(owner, Session):
            return EFFECT_CUSTOM if not owner.closed and owner.confirmed_signature in signatures else None
        device = self.cache.data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        if active.get("confidence") != ACTIVATION_MATCH:
            return None
        if not is_static_mode(mode) and "static_rgb" in active:
            return None
        if active.get("observable_signature") not in signatures:
            return None
        expected = active.get("static_rgb")
        if isinstance(expected, list):
            observed = [_observed_colours(state, n) for n in range(1, len(expected) + 1)]
            if all(isinstance(colour, tuple) and len(colour) == _RGB_CHANNELS for colour in observed) and any(
                colour is not None and _colours(colour) != observed[index] for index, colour in enumerate(expected)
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
        if entry.runtime_data.effect_confirmation != entry.runtime_data.effect_context:
            numbered = route is not None and route.destination_range is not None
            return EFFECT_CUSTOM if numbered or (route is not None and mode[0] == Start.SCENE) else None
        return active.get("item_id")
