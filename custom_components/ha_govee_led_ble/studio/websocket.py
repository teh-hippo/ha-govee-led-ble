"""Effect Studio WebSocket commands, with the payloads the bundled panel reads."""

import asyncio
import copy
from collections.abc import Callable, Coroutine
from functools import cache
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
from ..effects import scenes as scene_content
from ..effects.compiler import compile_content, content_route
from ..effects.content import (
    MAX_EFFECT_NAME_LENGTH,
    MAX_SAFE_INTEGER,
    EffectError,
    Item,
    check_document,
    check_timestamp,
)
from ..models.catalogue import Scene, SceneType, raw_catalogue
from ..models.vocab import Capability, Scenes
from ..protocol.writers.scene_groups import MAX_GROUPS
from ..runtime import intents
from ..runtime.commands import CompiledSubmission, DeviceCommandError
from ..storage import StorageError
from . import (
    UNCONFIRMED,
    SavedNameError,
    Session,
    SessionError,
    Studio,
    get_studio,
    loaded_entry,
    operation_error,
    public_record,
    source,
)
from . import projection as model_studio
from .saved import SourceKind
from .store import ConflictError, LimitError, NotFoundError

PREFIX = f"{DOMAIN}/editor"
_PARAMETER_KINDS = {
    SceneType.PLAIN: "none",
    SceneType.PALETTE: "palette",
    SceneType.LAYERED: "layers",
    SceneType.GRAFFITI: "opaque",
    SceneType.COMPOSE: "opaque",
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
SCENE_GROUP_LAYOUT = vol.All(
    [vol.Schema({vol.Required("lights"): _strict_int(1, 0xFFFF), vol.Required("reversed"): bool})],
    vol.Length(min=1, max=MAX_GROUPS),
)
CONSENT = vol.Schema(
    {
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("destination"): CODE,
        vol.Required("minimum"): CODE,
        vol.Required("maximum"): CODE,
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
            except DeviceCommandError as err:
                connection.send_error(msg["id"], *operation_error(err))
                return
            except Exception as err:
                code = next(
                    (c or getattr(err, "code", "invalid_format") for t, c in _CODES if isinstance(err, t)), None
                )
                if code is None:
                    if not isinstance(err, StorageError):
                        raise
                    code, message = "storage_failed", "Effect Studio could not access its stored data."
                else:
                    message = str(err)
                connection.send_error(msg["id"], code, message)
                return
            if result is not None:
                connection.send_result(msg["id"], result)

        return handler

    return decorate


def _devices(studio: Studio, hass: HomeAssistant, connection: ActiveConnection) -> list[dict[str, Any]]:
    out = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if loaded_entry(hass, entry.entry_id) is None or not entry.runtime_data.effect_categories:
            continue
        light, can_read, can_control = _access(hass, connection, entry)
        if can_read:
            out.append(studio.view.device_payload(entry, light, can_control))
    return out


@_command({"type": "devices"})
async def _list_devices(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    integration = await async_get_integration(hass, DOMAIN)
    return {
        "integration_version": integration.version and str(integration.version),
        "devices": _devices(studio, hass, connection),
    }


@_command({"type": "device", vol.Required("config_entry_id"): IDENTIFIER})
async def _device(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    light, _can_read, can_control = _access(hass, connection, entry)
    return {"device": studio.view.device_payload(entry, light, can_control)}


@_command(
    {
        "type": "validate",
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("content"): CONTENT,
    }
)
async def _validate(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    return {"compatibility": studio.saved.compatibility(entry, Item.new("Draft", msg["content"]))}


@_command({"type": "device/subscribe", vol.Required("config_entry_id"): IDENTIFIER})
async def _device_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=False)

    @callback
    def forward(*_args: Any) -> None:
        _light, can_read, can_control = _access(hass, connection, entry)
        if loaded_entry(hass, entry.entry_id) is not None and can_read:
            connection.send_event(msg["id"], {"device_state": studio.view.device_state_payload(entry, can_control)})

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


@cache
def _scene_catalogue(axis: Scenes) -> dict[str, Any]:
    raw = raw_catalogue(axis.catalogue)
    names = {int(c["id"]): c["name"] for c in raw["categories"]}
    parsed = list(axis.by_name.values())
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
                "display_name": scene.label,
                "selector_only": axis.by_selector(scene),
                "parameter_kind": _PARAMETER_KINDS[scene.scene_type],
                "speed": None
                if scene.speed_default is None
                else {
                    "minimum": scene.speed_range[0],
                    "maximum": scene.speed_range[1],
                    "default_index": scene.speed_default,
                }
                if scene.speed_range is not None
                else {
                    "option_count": scene.speed_options,
                    "default_index": scene.speed_default,
                },
            }
        )
    used = {scene["category_id"] for scene in listed}
    categories = [{"id": cid, "name": name} for cid, name in names.items() if cid in used]
    return {"enabled": True, "categories": categories, "scenes": listed}


def scene_catalogue(entry: ConfigEntry) -> dict[str, Any]:
    """Scenes this lamp's identity accepts, as the panel lists them."""
    model = entry.runtime_data.resolved
    axis = model.scenes if Capability.SCENE in model.capabilities else None
    if axis is None:
        return {"enabled": False, "categories": [], "scenes": []}
    return copy.deepcopy(_scene_catalogue(axis))


@_command({"type": "scene/catalogue/list", vol.Required("config_entry_id"): IDENTIFIER})
async def _scene_list(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"catalogue": scene_catalogue(_entry(hass, connection, msg, control=False))}


def _scene(entry: ConfigEntry, scene_id: int, effect_id: int) -> tuple[str, Scene, dict[str, Any]]:
    catalogue = scene_catalogue(entry)
    summary = next(
        (item for item in catalogue["scenes"] if item["scene_id"] == scene_id and item["effect_id"] == effect_id),
        None,
    )
    model = entry.runtime_data.resolved
    if summary is None or Capability.SCENE not in model.capabilities or model.scenes is None:
        raise NotFoundError("scene is not in this lamp's catalogue")
    found = [
        (key, scene)
        for key, scene in model.scenes.by_name.items()
        if scene.template == (scene_id, effect_id) and model.scenes.accepts(scene)
    ]
    if len(found) != 1:
        raise NotFoundError("scene is not in this lamp's catalogue")
    return *found[0], summary


def _scene_detail(hass: HomeAssistant, entry: ConfigEntry, scene_id: int, effect_id: int) -> dict[str, Any]:
    _key, scene, summary = _scene(entry, scene_id, effect_id)
    catalogue = scene_content.catalogue_content(entry.runtime_data.resolved, scene)
    defaults = get_defaults(hass)
    stored = None if defaults is None else defaults.scene(entry.entry_id, scene_id, effect_id)
    content = (
        catalogue
        if stored is None
        else scene_content.catalogue_content(
            entry.runtime_data.resolved,
            scene,
            bytes.fromhex(stored["canonical_body"]),
            stored.get("speed_index"),
        )
    )
    return {
        "scene": summary,
        "content": content,
        "catalogue_content": catalogue,
        "has_default": stored is not None,
    }


_SCENE = {
    vol.Required("config_entry_id"): IDENTIFIER,
    vol.Required("scene_id"): SAFE_INTEGER,
    vol.Required("effect_id"): SAFE_INTEGER,
}


@_command({"type": "scene/catalogue/get", **_SCENE})
async def _scene_get(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return _scene_detail(hass, _entry(hass, connection, msg, control=False), msg["scene_id"], msg["effect_id"])


@_command(
    {
        "type": "scene/default/set",
        **_SCENE,
        vol.Required("content"): CONTENT,
        vol.Required("updated_at"): vol.All(str, _timestamp),
    },
    admin=True,
)
async def _scene_default_set(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=False)
    model = entry.runtime_data.resolved
    _key, _scene_record, _summary = _scene(entry, msg["scene_id"], msg["effect_id"])
    await _defaults(hass).set_scene(
        entry.entry_id,
        model,
        msg["scene_id"],
        msg["effect_id"],
        msg["content"],
        msg["updated_at"],
        check=entry.runtime_data.device.check,
    )
    return _scene_detail(hass, entry, msg["scene_id"], msg["effect_id"])


@_command({"type": "library/list"})
async def _library_list(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return studio.saved.library_payload()


@_command({"type": "library/subscribe"})
async def _library_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    def forward() -> None:
        connection.send_event(msg["id"], studio.saved.library_payload())

    studio.library.listeners.add(forward)
    connection.subscriptions[msg["id"]] = lambda: studio.library.listeners.discard(forward)
    connection.send_result(msg["id"])
    forward()


@_command({"type": "library/get", vol.Required("item_id"): UUID_TEXT})
async def _library_get(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"item": studio.library.get(msg["item_id"]).to_dict()}


def _mutation(studio: Studio, item: Item) -> dict[str, Any]:
    return {"item": item.to_dict(), "library": studio.saved.library_payload()}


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
    return _mutation(studio, await studio.saved.create(msg["name"], msg["content"], msg.get("layer_labels")))


async def _update(studio: Studio, item_id: str, msg: dict[str, Any]) -> Any:
    args = (msg["name"], msg["content"], msg["expected_version"], msg["expected_updated_at"])
    return _mutation(studio, await studio.saved.update(item_id, *args, msg.get("layer_labels")))


@_command({"type": "library/update", vol.Required("item_id"): UUID_TEXT, **_WRITE}, admin=True)
async def _library_update(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return await _update(studio, msg["item_id"], msg)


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
    await studio.saved.delete(msg["item_id"], msg["expected_version"], msg["expected_updated_at"])
    return {"library": studio.saved.library_payload()}


@_command({"type": "library/name_status", vol.Required("name"): NAME, vol.Optional("excluding_item_id"): UUID_TEXT})
async def _name_status(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    kind, item = studio.saved.name_status(msg["name"], msg.get("excluding_item_id"))
    return {"status": {"kind": kind, **({"item": studio.saved.summary(item)} if item is not None else {})}}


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
}


def _diy_code(entry: ConfigEntry, content: dict[str, Any], msg: dict[str, Any]) -> int | None:
    """The DIY destination asked for; a consent must be for this light, its model's route and its range."""
    consent = msg.get("diy_destination_consent")
    code = msg.get("diy_code")
    model = entry.runtime_data.resolved
    route = content_route(model, content)
    destination = None if route is None else route.destination_range
    if destination is None:
        if consent is not None:
            raise EffectError("this effect has no DIY destinations to overwrite")
        return code
    if consent is None:
        low, high = destination
        raise EffectError(f"this effect needs confirmed DIY destination consent from {low} to {high}")
    if code is not None and consent["destination"] != code:
        raise EffectError("DIY destination consent conflicts with the requested selector")
    if (
        consent["config_entry_id"] != entry.entry_id
        or destination != (consent["minimum"], consent["maximum"])
        or consent["overwrite_confirmed"] is not True
        or not destination[0] <= consent["destination"] <= destination[1]
    ):
        raise EffectError("DIY destination consent is not for this light's destinations")
    return int(consent["destination"])


async def _run_apply(
    studio: Studio, entry: ConfigEntry, item: Item, kind: SourceKind, msg: dict[str, Any]
) -> dict[str, Any]:
    try:
        content = item.content
        record = await studio.apply(
            entry,
            content,
            source(item, kind),
            diy_code=_diy_code(entry, content, msg),
            operation_id=msg.get("operation_id"),
        )
    except EffectError as err:
        raise CommandError("unsupported_model", "The effect or its destination is not valid for this light.") from err
    except ValueError as err:
        raise CommandError(*operation_error(err)) from err
    except StorageError as err:
        raise CommandError("storage_failed", "Effect Studio could not save the result of the light operation.") from err
    return {"deployment": public_record(record)}


@_command(
    {
        "type": "apply",
        vol.Optional("item_id"): UUID_TEXT,
        vol.Optional("expected_version"): SAFE_INTEGER,
        vol.Optional("name"): NAME,
        vol.Optional("content"): CONTENT,
        vol.Optional("origin_kind"): vol.In(["catalogue_template"]),
        vol.Optional("origin_id"): IDENTIFIER,
        **_APPLY,
    }
)
async def _apply(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    entry = _entry(hass, connection, msg, control=True)
    saved = "item_id" in msg
    snapshot = "content" in msg
    if saved == snapshot:
        raise EffectError("apply requires exactly one saved item or content snapshot")
    if saved:
        if any(key in msg for key in ("name", "content", "origin_kind", "origin_id")) or "expected_version" not in msg:
            raise EffectError("saved apply requires item_id and expected_version only")
        item = studio.library.get(msg["item_id"])
        if item.version != msg["expected_version"]:
            raise ConflictError(f"effect version conflict; current version is {item.version}")
        return await _run_apply(studio, entry, item, SourceKind.SAVED_EFFECT, msg)
    if "expected_version" in msg:
        raise EffectError("snapshot apply does not take expected_version")
    return await _run_apply(studio, entry, _snapshot_item(msg), SourceKind.SNAPSHOT, msg)


def _snapshot_item(msg: dict[str, Any]) -> Item:
    if "origin_id" in msg and "origin_kind" not in msg:
        raise EffectError("origin ID requires an origin kind")
    origin = {"kind": msg["origin_kind"], "source_id": msg.get("origin_id")} if "origin_kind" in msg else None
    return Item.new(msg.get("name") or "Snapshot", msg["content"], origin)


@_command(
    {
        "type": "preview/apply",
        vol.Required("session_id"): UUID_TEXT,
        vol.Required("sequence"): SAFE_INTEGER,
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("updated_at"): vol.All(str, _timestamp),
        vol.Optional("name"): NAME,
        vol.Optional("content"): CONTENT,
        vol.Optional("origin_kind"): vol.In(["catalogue_template"]),
        vol.Optional("origin_id"): IDENTIFIER,
        vol.Optional("operation_id"): UUID_TEXT,
        vol.Optional("diy_code"): CODE,
        vol.Optional("diy_destination_consent"): CONSENT,
        vol.Optional("scene_id"): SAFE_INTEGER,
        vol.Optional("effect_id"): SAFE_INTEGER,
        vol.Optional("speed_index"): _strict_int(0, 0xFF),
    }
)
async def _preview(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    content_branch = "content" in msg
    scene_branch = "scene_id" in msg
    if content_branch == scene_branch:
        raise EffectError("preview apply requires exactly one content snapshot or catalogue scene")
    entry = _entry(hass, connection, msg, control=True)
    scene_identity = None
    diy_code = None
    if content_branch:
        if any(key in msg for key in ("scene_id", "effect_id", "speed_index")):
            raise EffectError("content preview does not take scene fields")
        try:
            diy_code = _diy_code(entry, msg["content"], msg)
        except EffectError as err:
            raise CommandError("unsupported_model", str(err)) from err
        content = Item.new(msg.get("name") or "Draft", msg["content"]).content
    else:
        rejected = (
            "content",
            "name",
            "origin_kind",
            "origin_id",
            "operation_id",
            "diy_code",
            "diy_destination_consent",
        )
        if any(key in msg for key in rejected) or "effect_id" not in msg:
            raise EffectError("scene preview requires scene_id and effect_id only")
        detail = _scene_detail(hass, entry, msg["scene_id"], msg["effect_id"])
        content = dict(detail["content"])
        if "speed_index" in msg:
            content["speed_index"] = msg["speed_index"]
        scene_identity = (msg["scene_id"], msg["effect_id"])
    session = studio.live.session(msg["session_id"], connection)
    await studio.live.preview(
        session,
        entry,
        msg["sequence"],
        content,
        scene_identity,
        diy_code=diy_code,
    )
    return {"accepted": True, "session_id": session.id, "sequence": msg["sequence"]}


@_command(
    {
        "type": "music/edit_retained",
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("mode"): IDENTIFIER,
        vol.Optional("expected_body_revision"): _strict_int(0, MAX_SAFE_INTEGER),
        vol.Required("parameters"): dict,
        vol.Optional("calm"): bool,
    }
)
async def _music_edit_retained(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    entry = _entry(hass, connection, msg, control=True)
    coordinator = entry.runtime_data
    submission = CompiledSubmission(coordinator.resolved)
    model = submission.model
    if (
        Capability.MUSIC not in model.capabilities
        or model.music is None
        or not any(mode.slug == msg["mode"] for mode in model.music.modes)
    ):
        raise NotFoundError("music mode is not in this lamp's catalogue")
    key = (entry.entry_id, msg["mode"])
    lock = studio.retained_music_locks.setdefault(key, asyncio.Lock())
    async with lock:
        current = studio.live.retained_music.get(key)
        if current is None:
            defaults = get_defaults(hass)
            record = None if defaults is None else defaults.template(entry.entry_id, f"template:music:{msg['mode']}")
            content = (
                catalogue_template(model, f"template:music:{msg['mode']}")
                if record is None
                else dict(record["content"])
            )
            current = {
                "revision": 0,
                "parameters": dict(content.get("parameters", {})),
                "calm": content.get("calm"),
                "palette": content.get("palette"),
                "colour": content.get("colour"),
                "sensitivity": content.get("sensitivity"),
            }
        expected = msg.get("expected_body_revision")
        if expected is not None and expected != current["revision"]:
            raise ConflictError(f"retained music revision conflict; current revision is {current['revision']}")
        parameters = {**current["parameters"], **msg["parameters"]}
        calm = msg.get("calm", current["calm"])
        palette = msg["parameters"].get("palette", current["palette"])
        if "palette" in parameters:
            parameters.pop("palette")
        content = {
            "kind": "music",
            "mode": msg["mode"],
            "sensitivity": current["sensitivity"],
            "colour": current["colour"],
            "calm": calm,
            "parameters": parameters,
            "palette": palette,
        }
        compiled = compile_content(model, content)
        if not isinstance(compiled.intent, intents.MusicIntent):
            raise EffectError("music retained edit did not compile as music")
        await studio.live.supersede(entry.entry_id, "music_edit")
        try:
            submission.check(coordinator.resolved)
            confirmed = await coordinator.submit(compiled.intent, submission=submission)
        except ValueError as err:
            raise CommandError(*operation_error(err)) from err
        if not confirmed:
            raise CommandError(UNCONFIRMED, "the light did not confirm the retained music edit")
        retained = studio.live.retain_music(entry, compiled.intent, revision=int(current["revision"]) + 1)
        if retained is None:
            raise EffectError("retained music mode has no companion body")
        studio.device_changed(entry.entry_id)
        return {"retained_music_edit": retained}


@_command(
    {"type": "preview/cancel", vol.Required("session_id"): UUID_TEXT, vol.Optional("config_entry_id"): IDENTIFIER}
)
async def _preview_cancel(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    session = _owned_session(studio, connection, msg["session_id"])
    if session is None or session.closed:
        return {"cancelled": True, "devices": []}
    if (
        session.entry_id
        and (entry := loaded_entry(hass, session.entry_id)) is not None
        and not _access(hass, connection, entry)[2]
    ):
        raise Unauthorized
    return {"cancelled": True, "devices": [await studio.live.cancel(session)]}


def _owned_session(studio: Studio, connection: ActiveConnection, session_id: str) -> Session | None:
    session = studio.live.sessions.get(session_id)
    if session is not None and session.owner is not connection:
        raise CommandError("preview_session_unauthorized", "the Live session belongs to another connection")
    return session


@_command({"type": "preview/stop", vol.Required("session_id"): UUID_TEXT, vol.Required("sequence"): SAFE_INTEGER})
async def _preview_stop(studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> Any:
    session = _owned_session(studio, connection, msg["session_id"])
    if session is not None and not session.closed:
        await studio.live.stop(session, msg["sequence"])
    return {"stopped": True}


@_command({"type": "preview/release", vol.Required("session_id"): UUID_TEXT})
async def _preview_release(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    session = _owned_session(studio, connection, msg["session_id"])
    if session is not None:
        await studio.live.release(session)
    return {"released": True}


@_command({"type": "preview/subscribe", vol.Required("session_id"): UUID_TEXT})
async def _preview_subscribe(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    session = studio.live.session(msg["session_id"], connection)

    def forward(status: dict[str, Any]) -> None:
        connection.send_event(msg["id"], status)

    connection.subscriptions[msg["id"]] = studio.live.listen(session, forward)  # also ends when the connection closes
    connection.send_result(msg["id"])
    if session.status is not None:
        forward(session.status)
    connection.send_event(msg["id"], {"snapshot_complete": True})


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
    editable = template_id.startswith(("template:music:", "template:video:"))
    defaults = get_defaults(hass) if editable else None
    stored = None if defaults is None else defaults.template(entry.entry_id, template_id)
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


def _layout(groups: list[dict[str, Any]]) -> tuple[tuple[int, bool], ...]:
    return tuple((group["lights"], group["reversed"]) for group in groups)


@_command(
    {
        "type": "scene_groups/layout/set",
        vol.Required("config_entry_id"): IDENTIFIER,
        vol.Required("expected"): SCENE_GROUP_LAYOUT,
        vol.Required("groups"): SCENE_GROUP_LAYOUT,
    }
)
async def _scene_group_layout_set(
    studio: Studio, hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> Any:
    """Save the lamp's group boundaries and directions; saved effects keep choosing only what plays on them."""
    entry = _entry(hass, connection, msg, control=True)
    coordinator = entry.runtime_data
    intent = intents.SetSceneGroupLayout(_layout(msg["expected"]), _layout(msg["groups"]))
    try:
        coordinator.device.check(intent)
        await studio.live.supersede(entry.entry_id, "scene_group_layout")
        confirmed = await coordinator.submit(intent)
    except ValueError as err:
        raise CommandError("invalid_format", str(err)) from err
    studio.device_changed(entry.entry_id)
    if not confirmed:
        raise CommandError(UNCONFIRMED, "the light did not confirm the scene group layout")
    return {"scene_groups": model_studio.scene_groups(coordinator.resolved)}


COMMANDS = (
    *(_list_devices, _device, _validate, _device_subscribe),
    *(_scene_list, _scene_get, _scene_default_set),
    *(_library_list, _library_subscribe, _library_get, _library_create, _library_update, _library_delete, _name_status),
    *(_user_state, _user_state_update, _apply),
    *(_preview, _preview_cancel, _preview_stop, _preview_release, _preview_subscribe),
    *(_music_edit_retained, _template_default, _template_default_set),
    _scene_group_layout_set,
)


@callback
def async_register(hass: HomeAssistant) -> None:
    for command in COMMANDS:
        websocket_api.async_register_command(hass, command)
