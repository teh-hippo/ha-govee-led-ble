"""Effect Studio WebSocket commands, with the payloads the bundled panel reads."""

from collections.abc import Callable, Coroutine
from typing import Any

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration

from ..const import DOMAIN, address_id
from ..defaults import Defaults, catalogue_template, get_defaults
from ..effects.compiler import COMPILER_VERSION, facts
from ..effects.content import (
    EFFECT_SCHEMA_VERSION,
    MAX_DEPLOYMENT_RECORDS,
    MAX_EDITOR_DEVICES,
    MAX_EFFECT_DOCUMENT_BYTES,
    MAX_EFFECT_NAME_LENGTH,
    MAX_LIBRARY_ITEMS,
    MAX_SAFE_INTEGER,
    MAX_SCENE_CATALOGUE_ENTRIES,
    EffectError,
    Item,
    check_document,
    check_timestamp,
)
from ..models.catalogue import SceneType, raw_catalogue, scenes, studio
from ..models.registry import MODELS
from ..storage import StorageError
from . import SavedNameError, SessionError, Studio, get_studio, loaded_entry, public_record, source
from .contracts import EDITOR_API_VERSION, LEGACY_CATALOGUE_SKU
from .store import ConflictError, LimitError, NotFoundError

CATALOGUE_SCHEMA_VERSION = 12
PREFIX = f"{DOMAIN}/editor"
_PARAMETER_KINDS = {
    SceneType.PLAIN: "none",
    SceneType.PALETTE: "palette",
    SceneType.LAYERED: "layers",
    SceneType.NATIVE: "layers",
}

type Handler = Callable[[HomeAssistant, ActiveConnection, dict[str, Any]], Any]
type Impl = Callable[[Studio, HomeAssistant, ActiveConnection, dict[str, Any]], Coroutine[Any, Any, Any]]


def _strict_int(low: int, high: int) -> Any:
    def validate(value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            raise vol.Invalid(f"expected an integer from {low} to {high}")
        return value

    return validate


def _document(value: object) -> dict[str, Any]:
    try:
        return dict(check_document(value, "effect content"))
    except EffectError as err:
        raise vol.Invalid(str(err)) from err


def _timestamp(value: object) -> str:
    try:
        return check_timestamp(value, "timestamp")
    except EffectError as err:
        raise vol.Invalid(str(err)) from err


IDENTIFIER = vol.All(str, vol.Length(min=1, max=255))
UUID_TEXT = vol.All(str, vol.Length(min=36, max=36))
NAME = vol.All(str, vol.Length(max=MAX_EFFECT_NAME_LENGTH))
SAFE_INTEGER = _strict_int(1, MAX_SAFE_INTEGER)
CODE = _strict_int(0, 0xFFFF)
CONTENT = vol.All(dict, _document)
LABELS = vol.All([_strict_int(1, 0xFF)], vol.Length(max=1024))
CONSENT = vol.Schema(
    {
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("model"): IDENTIFIER,
        vol.Required("destination"): CODE,
        vol.Required("minimum"): CODE,
        vol.Required("maximum"): CODE,
        vol.Required("route"): IDENTIFIER,
        vol.Required("authority"): IDENTIFIER,
        vol.Required("overwrite_confirmed"): True,
    }
)


def _primary_light(hass: HomeAssistant, entry: ConfigEntry) -> er.RegistryEntry | None:
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("light", DOMAIN, address_id(entry.unique_id or ""))
    row = registry.async_get(entity_id) if entity_id else None
    return row if row is not None and row.config_entry_id == entry.entry_id else None


def _access(hass: HomeAssistant, connection: ActiveConnection, entry: ConfigEntry) -> tuple[str | None, bool, bool]:
    """The primary light and whether this user may read and control it (Studio follows its entity policy)."""
    row = _primary_light(hass, entry)
    light = row.entity_id if row is not None and row.disabled_by is None else None
    if connection.user.is_admin:
        return light, True, True
    if row is None:
        return light, False, False
    control = connection.user.permissions.check_entity(row.entity_id, POLICY_CONTROL)
    return light, control or connection.user.permissions.check_entity(row.entity_id, POLICY_READ), control


def _entry(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any], control: bool) -> ConfigEntry:
    entry = loaded_entry(hass, msg["config_entry_id"])
    if entry is None:
        raise CommandError("not_found", "target config entry is not loaded")
    _light, can_read, can_control = _access(hass, connection, entry)
    if not (can_control if control else can_read):
        raise CommandError("unauthorized", "target config entry is not permitted")
    return entry


class CommandError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


_CODES: tuple[tuple[type[BaseException], str], ...] = (
    (CommandError, ""),
    (SessionError, ""),
    (SavedNameError, ""),
    (Unauthorized, "unauthorized"),
    (NotFoundError, "not_found"),
    (ConflictError, "conflict"),
    (LimitError, "limit_reached"),
    (StorageError, "storage_unavailable"),
    (EffectError, "invalid_format"),
)


def _command(schema: dict[Any, Any], *, admin: bool = False) -> Callable[[Impl], Handler]:
    """Register-ready async handler that maps failures onto the panel's error codes."""

    def decorate(func: Impl) -> Handler:
        @websocket_api.websocket_command({vol.Required("type"): f"{PREFIX}/{schema.pop('type')}", **schema})
        @websocket_api.async_response
        async def handler(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
            studio = get_studio(hass)
            try:
                if studio is None:
                    raise CommandError("storage_unavailable", "Effect Studio storage is unavailable")
                if admin and not connection.user.is_admin:
                    raise Unauthorized
                result = await func(studio, hass, connection, msg)
            except Exception as err:
                code = next(
                    (c or getattr(err, "code", "invalid_format") for t, c in _CODES if isinstance(err, t)), None
                )
                if code is None:
                    raise
                connection.send_error(msg["id"], code, str(err))
                return
            if result is not None:
                connection.send_result(msg["id"], result)

        return handler

    return decorate


@_command({"type": "info"})
async def _info(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    integration = await async_get_integration(hass, DOMAIN)
    return {
        "api_version": EDITOR_API_VERSION,
        "effect_schema_version": EFFECT_SCHEMA_VERSION,
        "compiler_version": COMPILER_VERSION,
        "integration_version": integration.version and str(integration.version),
        "limits": {
            "effect_name": MAX_EFFECT_NAME_LENGTH,
            "effect_document_bytes": MAX_EFFECT_DOCUMENT_BYTES,
            "devices": MAX_EDITOR_DEVICES,
            "library_items": MAX_LIBRARY_ITEMS,
            "deployment_records": MAX_DEPLOYMENT_RECORDS,
            "scene_catalogue_entries": MAX_SCENE_CATALOGUE_ENTRIES,
            "preview_sequence": MAX_SAFE_INTEGER,
        },
    }


def _devices(studio: Studio, hass: HomeAssistant, connection: ActiveConnection) -> list[dict[str, Any]]:
    out = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if loaded_entry(hass, entry.entry_id) is None or not entry.runtime_data.effect_categories:
            continue
        light, can_read, can_control = _access(hass, connection, entry)
        if can_read:
            out.append(studio.device_payload(entry, light, can_read, can_control))
    return out


@_command({"type": "devices"})
async def _list_devices(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"devices": _devices(studio, hass, connection)}


@_command({"type": "device", vol.Required("config_entry_id"): IDENTIFIER, vol.Optional("content"): CONTENT})
async def _device(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    if "content" in msg:
        return {"compatibility": studio.compatibility(entry, Item.new("Draft", msg["content"]))}
    light, can_read, can_control = _access(hass, connection, entry)
    return {"device": studio.device_payload(entry, light, can_read, can_control)}


@_command({"type": "device/subscribe", vol.Required("config_entry_id"): IDENTIFIER})
async def _device_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=False)

    @callback
    def forward(*_args: Any) -> None:
        light, can_read, can_control = _access(hass, connection, entry)
        if loaded_entry(hass, entry.entry_id) is not None and can_read:
            connection.send_event(msg["id"], {"device": studio.device_payload(entry, light, can_read, can_control)})

    def changed(entry_id: str) -> None:
        if entry_id == entry.entry_id:
            forward()

    unsubscribe = entry.runtime_data.async_add_listener(forward)
    studio.library.listeners.add(forward)
    studio.device_listeners.add(changed)

    def stop() -> None:
        unsubscribe()
        studio.library.listeners.discard(forward)
        studio.device_listeners.discard(changed)

    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    forward()


def _catalogues() -> dict[str, Any]:
    return {sku: data["catalogue"] for sku, model in MODELS.items() if (data := studio(model.folder)) is not None}


@_command({"type": "custom/catalogue"})
async def _custom_catalogue(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    models = _catalogues()
    legacy = models[LEGACY_CATALOGUE_SKU]
    return {"catalogue": {"schema_version": CATALOGUE_SCHEMA_VERSION, **legacy, "models": models}}


def scene_catalogue(entry: ConfigEntry) -> dict[str, Any]:
    """Scenes this lamp's identity accepts, as the panel lists them."""
    coordinator = entry.runtime_data
    axis = coordinator.resolved.scenes
    if axis is None:
        return {"schema_version": 1, "sku": coordinator.model.sku, "enabled": False, "categories": [], "scenes": []}
    raw = raw_catalogue(axis.catalogue)
    names = {int(c["id"]): c["name"] for c in raw["categories"]}
    parsed = list(scenes(axis.catalogue).values())
    listed = []
    for effect, scene in zip(raw["effects"], parsed, strict=True):
        if not axis.accepts(scene):
            continue
        listed.append(
            {
                "scene_id": int(effect["scene_id"]),
                "effect_id": int(effect["effect_id"]),
                "category_id": int(effect["category_id"]),
                "category": names[int(effect["category_id"])],
                "name": effect["name"],
                "variant": effect.get("variant", ""),
                "display_name": scene.label,
                "scene_type": scene.scene_type,
                "selector_only": False,
                "parameter_kind": _PARAMETER_KINDS[scene.scene_type],
                "speed": None
                if scene.speed_default is None
                else {
                    "option_count": scene.speed_options,
                    "default_index": scene.speed_default,
                    **({"layer_speeds": [list(row) for row in scene.native_speeds]} if scene.native_speeds else {}),
                },
            }
        )
    used = {scene["category_id"] for scene in listed}
    categories = [{"id": cid, "name": name} for cid, name in names.items() if cid in used]
    return {"schema_version": 1, "sku": raw["sku"], "enabled": True, "categories": categories, "scenes": listed}


@_command({"type": "scene/catalogue/list", vol.Required("config_entry_id"): IDENTIFIER})
async def _scene_list(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"catalogue": scene_catalogue(_entry(hass, connection, msg, control=False))}


@_command({"type": "library/list"})
async def _library_list(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return studio.library_payload()


@_command({"type": "library/subscribe"})
async def _library_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    def forward() -> None:
        connection.send_event(msg["id"], studio.library_payload())

    studio.library.listeners.add(forward)
    connection.subscriptions[msg["id"]] = lambda: studio.library.listeners.discard(forward)
    connection.send_result(msg["id"])
    forward()


@_command({"type": "library/get", vol.Required("item_id"): UUID_TEXT})
async def _library_get(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"item": studio.library.get(msg["item_id"]).to_dict()}


def _mutation(studio: Studio, item: Any) -> dict[str, Any]:
    return {"item": item.to_dict(), "library": studio.library_payload()}


_WRITE = {
    vol.Required("name"): NAME,
    vol.Required("content"): CONTENT,
    vol.Required("expected_version"): SAFE_INTEGER,
    vol.Required("expected_updated_at"): vol.All(str, _timestamp),
    vol.Optional("layer_labels"): LABELS,
}


@_command(
    {
        "type": "library/create",
        vol.Required("name"): NAME,
        vol.Required("content"): CONTENT,
        vol.Optional("layer_labels"): LABELS,
    },
    admin=True,
)
async def _library_create(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return _mutation(studio, await studio.create(msg["name"], msg["content"], msg.get("layer_labels")))


async def _update(studio: Studio, item_id: str, msg: dict[str, Any]) -> Any:
    args = (msg["name"], msg["content"], msg["expected_version"], msg["expected_updated_at"])
    return _mutation(studio, await studio.update(item_id, *args, msg.get("layer_labels")))


@_command({"type": "library/update", vol.Required("item_id"): UUID_TEXT, **_WRITE}, admin=True)
async def _library_update(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return await _update(studio, msg["item_id"], msg)


@_command({"type": "library/overwrite", vol.Required("target_item_id"): UUID_TEXT, **_WRITE}, admin=True)
async def _library_overwrite(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return await _update(studio, msg["target_item_id"], msg)


@_command(
    {
        "type": "library/delete",
        vol.Required("item_id"): UUID_TEXT,
        vol.Required("expected_version"): SAFE_INTEGER,
        vol.Required("expected_updated_at"): vol.All(str, _timestamp),
    },
    admin=True,
)
async def _library_delete(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    await studio.delete(msg["item_id"], msg["expected_version"], msg["expected_updated_at"])
    return {"library": studio.library_payload()}


@_command({"type": "library/name_status", vol.Required("name"): NAME, vol.Optional("excluding_item_id"): UUID_TEXT})
async def _name_status(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    kind, item = studio.name_status(msg["name"], msg.get("excluding_item_id"))
    return {"status": {"kind": kind, **({"item": studio.summary(item)} if item is not None else {})}}


@_command({"type": "deployment/subscribe"}, admin=True)
async def _deployments(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    def forward(_record: Any = None) -> None:
        records = studio.deployments.records()
        public = [public_record(r) for r in records]
        connection.send_event(
            msg["id"], {"version": studio.deployments.document.data["version"], "deployments": public}
        )

    studio.deployments.listeners.add(forward)
    connection.subscriptions[msg["id"]] = lambda: studio.deployments.listeners.discard(forward)
    connection.send_result(msg["id"])
    forward()


@_command({"type": "user_state/get"})
async def _user_state(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"user_state": studio.user_state(connection.user.id)}


@_command(
    {
        "type": "user_state/update",
        vol.Optional("selected_config_entry_id"): IDENTIFIER,
        vol.Required("navigation"): dict,
    }
)
async def _user_state_update(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    state = studio.set_user_state(connection.user.id, msg.get("selected_config_entry_id"), msg["navigation"])
    return {"user_state": state}


_APPLY = {
    vol.Required("config_entry_id"): IDENTIFIER,
    vol.Required("updated_at"): vol.All(str, _timestamp),
    vol.Optional("operation_id"): UUID_TEXT,
    vol.Optional("diy_code"): CODE,
    vol.Optional("diy_destination_consent"): CONSENT,
    vol.Optional("live"): bool,
}


def _diy_code(entry: ConfigEntry, msg: dict[str, Any]) -> int | None:
    """The DIY destination asked for; a consent must be for this light, its model's route and its range."""
    consent = msg.get("diy_destination_consent")
    code = msg.get("diy_code")
    if consent is None:
        return code
    if code is not None and consent["destination"] != code:
        raise EffectError("DIY destination consent conflicts with the requested selector")
    model = entry.runtime_data.model
    catalogue = facts(model)["catalogue"]
    asked = (consent["config_entry_id"], consent["model"], consent["route"], consent["minimum"], consent["maximum"])
    granted = (
        entry.entry_id,
        model.sku,
        catalogue.get("diy_destination_route"),
        catalogue.get("diy_destination_min"),
        catalogue.get("diy_destination_max"),
    )
    if asked != granted:
        raise EffectError("DIY destination consent is not for this light's destinations")
    return int(consent["destination"])


async def _run_apply(studio: Studio, entry: ConfigEntry, item: Any, kind: str, msg: dict[str, Any]) -> Any:
    try:
        record = await studio.apply(
            entry,
            item.content,
            source(item, kind),
            diy_code=_diy_code(entry, msg),
            operation_id=msg.get("operation_id"),
        )
    except EffectError as err:
        raise CommandError("unsupported_model", str(err)) from err
    except Exception as err:
        raise CommandError("apply_failed", type(err).__name__) from err
    return {"deployment": public_record(record)}


@_command(
    {"type": "apply", vol.Required("item_id"): UUID_TEXT, vol.Required("expected_version"): SAFE_INTEGER, **_APPLY}
)
async def _apply(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=True)
    item = studio.library.get(msg["item_id"])
    if item.version != msg["expected_version"]:
        raise ConflictError(f"effect version conflict; current version is {item.version}")
    return await _run_apply(studio, entry, item, "saved_effect", msg)


_SNAPSHOT = {
    vol.Required("name"): NAME,
    vol.Required("content"): CONTENT,
    vol.Optional("origin_kind"): vol.In(["catalogue_template"]),
    vol.Optional("origin_id"): IDENTIFIER,
}


def _snapshot_item(msg: dict[str, Any]) -> Any:
    if "origin_id" in msg and "origin_kind" not in msg:
        raise EffectError("origin ID requires an origin kind")
    origin = {"kind": msg["origin_kind"], "source_id": msg.get("origin_id")} if "origin_kind" in msg else None
    return Item.new(msg["name"] or "Snapshot", msg["content"], origin)


@_command({"type": "apply_snapshot", **_SNAPSHOT, **_APPLY})
async def _apply_snapshot(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=True)
    return await _run_apply(studio, entry, _snapshot_item(msg), "snapshot", msg)


@_command(
    {
        "type": "preview/apply_snapshot",
        vol.Required("session_id"): UUID_TEXT,
        vol.Required("sequence"): SAFE_INTEGER,
        vol.Optional("persist_default", default=False): bool,
        **_SNAPSHOT,
        **_APPLY,
    }
)
async def _preview(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=True)
    default = None
    if msg["persist_default"]:
        if not connection.user.is_admin:
            raise Unauthorized
        if msg.get("origin_kind") != "catalogue_template" or "origin_id" not in msg:
            raise CommandError("invalid_format", "a Live default names the catalogue template it replaces")
        _template_detail(hass, entry, msg["origin_id"])
        default = (_defaults(hass), msg["origin_id"], msg["updated_at"])
    session = studio.session(msg["session_id"], connection)
    await studio.preview(session, entry, msg["sequence"], _snapshot_item(msg).content, default)
    return {"accepted": True, "session_id": session.id, "sequence": session.sequence}


@_command(
    {"type": "preview/cancel", vol.Required("session_id"): UUID_TEXT, vol.Optional("config_entry_id"): IDENTIFIER}
)
async def _preview_cancel(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return {"cancelled": True, "devices": await _end(studio, connection, msg["session_id"])}


@_command({"type": "preview/session/close", vol.Required("session_id"): UUID_TEXT})
async def _preview_close(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"closed": True, "devices": await _end(studio, connection, msg["session_id"])}


async def _end(studio: Studio, connection: ActiveConnection, session_id: str) -> list[dict[str, Any]]:
    """End a Live session this connection owns, putting its light back."""
    if (session := studio.sessions.get(session_id)) is None:
        return []
    if session.owner is not connection:
        raise CommandError("preview_session_unauthorized", "the Live session belongs to another connection")
    return [await studio.cancel(session)]


@_command({"type": "preview/subscribe", vol.Required("session_id"): UUID_TEXT})
async def _preview_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    session = studio.session(msg["session_id"], connection)

    def forward(status: dict[str, Any]) -> None:
        connection.send_event(msg["id"], status)

    connection.subscriptions[msg["id"]] = studio.listen(session, forward)  # also ends when the connection closes
    connection.send_result(msg["id"])
    if session.status is not None:
        forward(session.status)
    connection.send_event(msg["id"], {"snapshot_complete": True})


@_command({"type": "preview/health/subscribe"})
async def _health_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    connection.subscriptions[msg["id"]] = lambda: None
    connection.send_result(msg["id"])
    for device in _devices(studio, hass, connection):
        connection.send_event(msg["id"], {"health": device["preview_health"]})


@_command({"type": "preview/health/check", vol.Required("config_entry_id"): IDENTIFIER})
async def _health_check(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    return {"health": studio.health(entry.entry_id)}


_TEMPLATE = {vol.Required("config_entry_id"): IDENTIFIER, vol.Required("template_id"): IDENTIFIER}


def _defaults(hass: HomeAssistant) -> Defaults:
    if (defaults := get_defaults(hass)) is None:
        raise StorageError("saved effect defaults are unavailable")
    return defaults


def _template_detail(hass: HomeAssistant, entry: ConfigEntry, template_id: str) -> dict[str, Any]:
    """The lamp's version of a template, the catalogue's, and whether the lamp keeps its own."""
    model = entry.runtime_data.resolved
    try:
        catalogue = catalogue_template(model, template_id)
    except KeyError as err:
        raise NotFoundError(str(err)) from err
    stored = _defaults(hass).template(entry.entry_id, template_id)
    stored = stored if stored is not None and stored.get("model") == model.sku else None
    content = catalogue if stored is None else stored["content"]
    return {"template_id": template_id, "content": content, "catalogue_content": catalogue, "has_default": bool(stored)}


@_command({"type": "template/default/get", **_TEMPLATE})
async def _template_default(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return _template_detail(hass, _entry(hass, connection, msg, control=False), msg["template_id"])


@_command(
    {
        "type": "template/default/set",
        **_TEMPLATE,
        vol.Required("content"): CONTENT,
        vol.Required("updated_at"): vol.All(str, _timestamp),
    },
    admin=True,
)
async def _template_default_set(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    detail = _template_detail(hass, entry, msg["template_id"])  # an unknown template is not found
    model = entry.runtime_data.resolved
    await _defaults(hass).set_template(entry.entry_id, model, detail["template_id"], msg["content"], msg["updated_at"])
    return _template_detail(hass, entry, msg["template_id"])


@_command({"type": "template/default/reset", **_TEMPLATE}, admin=True)
async def _template_default_reset(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    _template_detail(hass, entry, msg["template_id"])
    await _defaults(hass).reset_template(entry.entry_id, msg["template_id"])
    return _template_detail(hass, entry, msg["template_id"])


def _not_yet(name: str) -> None:
    """A command the panel offers that this release does not serve yet; the panel gets an error, never silence."""

    @_command({"type": name})
    async def handler(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
        raise CommandError("unsupported_model", f"{name} is not available in this release")

    _UNAVAILABLE.append(handler)


_UNAVAILABLE: list[Any] = []
for _name in (
    "scene/catalogue/get",
    "scene/apply",
    "scene/reset",
    "scene/default/set",
    "preview/apply_scene",
    "music/edit_retained",
):
    _not_yet(_name)

COMMANDS = (
    *(_info, _list_devices, _device, _device_subscribe, _custom_catalogue, _scene_list, _library_list),
    *(_library_subscribe, _library_get, _library_create, _library_update, _library_overwrite, _library_delete),
    *(_name_status, _deployments, _user_state, _user_state_update, _apply, _apply_snapshot, _preview),
    *(_preview_cancel, _preview_close, _preview_subscribe, _health_subscribe, _health_check),
    *(_template_default, _template_default_set, _template_default_reset),
    *_UNAVAILABLE,
)


@callback
def async_register(hass: HomeAssistant) -> None:
    for command in COMMANDS:
        websocket_api.async_register_command(hass, command)
