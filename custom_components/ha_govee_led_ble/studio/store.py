"""Effect Studio storage: seven versioned documents, migrated only through Home Assistant's Store.

Documents stay as the previous release wrote them. Each loads through its own versioned Store migration;
current-version documents are never rewritten on load.
"""

import asyncio
import copy
import logging
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR, Store, get_internal_store_manager
from homeassistant.util.file import write_utf8_file_atomic

from ..const import DOMAIN
from ..effects.content import (
    EFFECT_SCHEMA_VERSION,
    MAX_DEPLOYMENT_RECORDS,
    MAX_LIBRARY_ITEMS,
    MAX_SAFE_INTEGER,
    RETIRED_KINDS,
    EffectError,
    Item,
    canonical_hash,
    content_document,
    migrate_painted_v1,
)

_LOGGER = logging.getLogger(__name__)

type Doc = dict[str, Any]
type Migration = Callable[[int, int, Doc], Awaitable[Doc]]

LIBRARY = f"{DOMAIN}.effect_library"
DEPLOYMENTS = f"{DOMAIN}.effect_deployments"
DEVICE_CACHE = f"{DOMAIN}.effect_device_cache"
USER_STATE = f"{DOMAIN}.effect_user_state"
SCENE_DEFAULTS = f"{DOMAIN}.native_scene_defaults"
TEMPLATE_DEFAULTS = f"{DOMAIN}.catalogue_template_defaults"
WORKSPACES = f"{DOMAIN}.active_effect_workspaces"
MIGRATION_BACKUP = f"{DOMAIN}.effect_migration_backup"
LEGACY_DRAFTS = f"{DOMAIN}.effect_drafts"
IN_FLIGHT = {"uploading", "activating", "verifying", "recovering"}

# Stored versions (major, minor) that migrations recognise, oldest first, each named for what it holds.
_LIBRARY_REVISIONS = (1, 1)  # up to here: every revision of each effect
_LIBRARY_SCHEMA_1_ITEMS = (2, 0)  # items in effect schema 1
_LIBRARY_RETIRED_KINDS = (2, 3)  # up to here: effects of kinds since retired
_LIBRARY = (2, 4)
_DEPLOYMENTS_SNAPSHOTS = (1, 3)  # up to here: snapshots and revisions on each record
_DEPLOYMENTS = (2, 0)
_DEVICE_CACHE_FIRST = (1, 2)
_DEVICE_CACHE = (2, 1)
_USER_STATE_PREFERENCES = (1, 1)  # up to here: preferences instead of navigation
_USER_STATE_SPECIAL_DIY = (2, 0)  # navigation may name the retired "special-diy" category
_USER_STATE = (2, 1)
_FIRST = (1, 0)


class StorageError(RuntimeError):
    """Stored Studio data cannot be read; Studio stays off and lights keep working."""


class ConflictError(StorageError):
    """A write was based on an older version of the item."""


class NotFoundError(StorageError):
    """No such item."""


class LimitError(StorageError):
    """A bounded collection is full."""


class _Store(Store[Doc]):
    def __init__(self, hass: HomeAssistant, key: str, version: int, minor: int, migrate: Migration) -> None:
        super().__init__(hass, version, key, private=True, atomic_writes=True, minor_version=minor)
        self._migrate = migrate

    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: Doc) -> Doc:
        try:
            return await self._migrate(old_major_version, old_minor_version, old_data)
        except (EffectError, KeyError, TypeError, AttributeError) as err:
            raise StorageError(f"{self.key} {old_major_version}.{old_minor_version} cannot migrate: {err}") from err


def _within(version: tuple[int, int], newest: tuple[int, int]) -> bool:
    """Whether a stored version is `newest` or an earlier minor of the same major."""
    return version[0] == newest[0] and version[1] <= newest[1]


def _accept(newest: tuple[int, int], *also: tuple[int, int]) -> Migration:
    """A store whose older versions are read unchanged."""

    async def migrate(major: int, minor: int, data: Doc) -> Doc:
        if any(_within((major, minor), version) for version in (newest, *also)):
            return data
        raise StorageError(f"cannot read store version {major}.{minor}")

    return migrate


async def _migrate_library(major: int, minor: int, data: Doc) -> Doc:
    version = (major, minor)
    if _within(version, _LIBRARY_RETIRED_KINDS):
        items = {k: v for k, v in data["items"].items() if v.get("content", {}).get("kind") not in RETIRED_KINDS}
        if version != _LIBRARY_SCHEMA_1_ITEMS:
            return {"items": items, "generation": data.get("generation", 0)}
        for key, stored in items.items():
            raw = {**stored, "schema_version": EFFECT_SCHEMA_VERSION}
            raw["content"] = migrate_painted_v1(content_document(raw["content"]))
            raw["content_hash"] = canonical_hash(raw["content"])
            items[key] = Item.from_dict(raw).to_dict()
        return {"items": items, "generation": 0}
    if not _within(version, _LIBRARY_REVISIONS):
        raise StorageError(f"cannot read effect library version {major}.{minor}")
    updated_at = datetime.now(UTC).isoformat()
    items = {}
    for key, resource in data["resources"].items():  # the head revision survives
        if resource.get("deleted") is True:
            continue
        raw = resource["revisions"][str(resource["head_revision"])]
        if raw.get("content", {}).get("kind") in RETIRED_KINDS:
            continue
        content = migrate_painted_v1(content_document(raw["content"]))
        provenance = raw.get("provenance", {})
        item = Item(
            id=str(UUID(str(raw["id"]))),
            version=resource["head_revision"],
            updated_at=updated_at,
            name=str(raw["name"]),
            content=content,
            origin={"kind": provenance.get("source_kind", "migrated"), "source_id": provenance.get("source_id")},
            target_hint=raw.get("target_hint"),
            extensions=dict(raw.get("extensions", {})),
        )
        if item.id != key:
            raise StorageError(f"legacy effect {key} has mismatched identity")
        items[key] = item.to_dict()
    return {"items": items, "generation": 0}


async def _migrate_deployments(major: int, minor: int, data: Doc) -> Doc:
    if (major, minor) == _DEPLOYMENTS:
        return data
    if not _within((major, minor), _DEPLOYMENTS_SNAPSHOTS):
        raise StorageError(f"cannot read deployment store version {major}.{minor}")
    records = {}
    for key, raw in data["records"].items():
        record = dict(raw)
        if (item_id := raw.get("item_id")) is not None:
            source = ("saved_effect", str(item_id), "migrated", None, raw["artifact_sha256"], raw.get("item_revision"))
        else:
            snapshot = raw["snapshot"]
            provenance = snapshot["provenance"]
            content = migrate_painted_v1(content_document(snapshot["content"]))
            origin = (provenance.get("source_kind", "migrated"), provenance.get("source_id"))
            source = ("snapshot", str(snapshot["name"]), *origin, canonical_hash(content), None)
        *described, item_version = source
        keys = ("source_kind", "selector_label", "source_origin_kind", "source_origin_id", "source_content_hash")
        record.update(zip(keys, described, strict=True))
        record.update(item_id=item_id, item_version=item_version)
        for retired in ("item_revision", "snapshot_id", "snapshot"):
            record.pop(retired, None)
        records[str(key)] = record
    return {"version": data["revision"], "records": records}


async def _migrate_user_state(major: int, minor: int, data: Doc) -> Doc:
    if (major, minor) == _USER_STATE:
        return data
    users: dict[str, Any] = {}
    if (major, minor) == _USER_STATE_SPECIAL_DIY:
        for key, state in data["users"].items():
            navigation = state.get("navigation") if isinstance(state, Mapping) else None
            if isinstance(navigation, Mapping) and navigation.get("custom_category") == "special-diy":
                users[str(key)] = {
                    **state,
                    "navigation": {k: v for k, v in navigation.items() if k != "custom_category"},
                }
            else:
                users[str(key)] = state
        return {"users": users}
    if not _within((major, minor), _USER_STATE_PREFERENCES):
        raise StorageError(f"cannot read user-state store version {major}.{minor}")
    for key, state in data["users"].items():
        preferences = state.get("preferences", {})
        navigation = {}
        if "section" in preferences:
            navigation["section"] = preferences["section"]
        if "selected_item_id" in preferences:
            navigation["item_id"] = preferences["selected_item_id"]
        users[str(key)] = {
            "owner_id": state.get("owner_id"),
            "recent_colours": state.get("recent_colours", []),
            "selected_config_entry_id": preferences.get("selected_config_entry_id"),
            "navigation": navigation,
        }
    return {"users": users}


# key: (version, minor, migration, empty document)
STORES: dict[str, tuple[int, int, Migration, Doc]] = {
    LIBRARY: (*_LIBRARY, _migrate_library, {"items": {}, "generation": 0}),
    DEPLOYMENTS: (*_DEPLOYMENTS, _migrate_deployments, {"version": 0, "records": {}}),
    DEVICE_CACHE: (*_DEVICE_CACHE, _accept(_DEVICE_CACHE, _DEVICE_CACHE_FIRST), {"devices": {}}),
    USER_STATE: (*_USER_STATE, _migrate_user_state, {"users": {}}),
    SCENE_DEFAULTS: (*_FIRST, _accept(_FIRST), {"devices": {}}),
    TEMPLATE_DEFAULTS: (*_FIRST, _accept(_FIRST), {"devices": {}}),
    WORKSPACES: (*_FIRST, _accept(_FIRST), {"devices": {}}),
}


class Document:
    """One loaded store; `data` is the document as stored."""

    def __init__(self, hass: HomeAssistant, key: str) -> None:
        version, minor, migrate, self._empty = STORES[key]
        self.store = _Store(hass, key, version, minor, migrate)
        self.data: Doc = {}
        self.lock = asyncio.Lock()

    async def load(self) -> None:
        stored = await self.store.async_load()
        self.data = copy.deepcopy(self._empty) if stored is None else stored
        shape = (key for key, value in self._empty.items() if isinstance(value, dict))
        if not isinstance(self.data, dict) or not all(isinstance(self.data.get(key), dict) for key in shape):
            raise StorageError(f"{self.store.key} is malformed")

    async def update(self, change: Callable[[Doc], Doc]) -> Doc:
        """Apply `change` to the latest document and save it; concurrent writers queue, so none is lost."""
        async with self.lock:
            data = change(self.data)
            await self.store.async_save(data)
            self.data = data
            return data


class Library:
    """Saved effects, keyed by id, with a generation that every write advances."""

    def __init__(self, document: Document) -> None:
        self.document = document
        self.listeners: set[Callable[[], None]] = set()
        self._parsed: tuple[dict[str, Any], dict[str, Item]] | None = None  # every write replaces the stored dict

    def validate(self) -> None:
        items = self.document.data["items"]
        if len(items) > MAX_LIBRARY_ITEMS:
            raise LimitError(f"effect library must not exceed {MAX_LIBRARY_ITEMS} items")
        for key, raw in items.items():
            try:
                item = Item.from_dict(raw)
            except EffectError as err:
                raise StorageError(f"effect {key} is invalid: {err}") from err
            if item.id != key:
                raise StorageError(f"effect {key} has mismatched identity")

    @property
    def generation(self) -> int:
        return int(self.document.data.get("generation", 0))

    def _items(self) -> dict[str, Item]:
        """Parsed once per stored library, not on every read."""
        stored = self.document.data["items"]
        if self._parsed is None or self._parsed[0] is not stored:
            self._parsed = (stored, {key: Item.from_dict(raw) for key, raw in stored.items()})
        return self._parsed[1]

    def items(self) -> list[Item]:
        return list(self._items().values())

    def get(self, item_id: str) -> Item:
        item = self._items().get(item_id)
        if item is None:
            raise NotFoundError(f"effect {item_id} does not exist")
        return item

    def expect(self, item_id: str, version: int, updated_at: str) -> Item:
        item = self.get(item_id)
        if (item.version, item.updated_at) != (version, updated_at):
            raise ConflictError(f"effect version conflict; current version is {item.version}")
        return item

    async def put(self, item: Item, *, new: bool) -> None:
        def change(items: dict[str, Any]) -> dict[str, Any]:
            if new and (item.id in items or len(items) >= MAX_LIBRARY_ITEMS):
                raise LimitError(f"effect library must not exceed {MAX_LIBRARY_ITEMS} items")
            return {**items, item.id: item.to_dict()}

        await self._commit(change)

    async def delete(self, item_id: str) -> None:
        await self._commit(lambda items: {k: v for k, v in items.items() if k != item_id})

    async def _commit(self, change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        def apply(data: Doc) -> Doc:
            generation = int(data.get("generation", 0))
            if generation >= MAX_SAFE_INTEGER:
                raise LimitError("effect library generation is exhausted")
            return {"items": change(data["items"]), "generation": generation + 1}

        await self.document.update(apply)
        for listener in tuple(self.listeners):
            listener()


class Deployments:
    """Deployment records. Work interrupted by a restart is not left looking in progress."""

    def __init__(self, document: Document) -> None:
        self.document = document
        self.listeners: set[Callable[[dict[str, Any]], None]] = set()

    async def settle_interrupted(self) -> None:
        changed = {}
        for key, record in self.document.data["records"].items():
            if record.get("phase") == "compiling":
                changed[key] = {**record, "phase": "failed", "error_code": "home_assistant_restarted_before_write"}
            elif record.get("phase") in IN_FLIGHT:
                changed[key] = {**record, "phase": "uncertain", "error_code": "home_assistant_restarted"}
        if changed:
            await self.document.update(lambda d: {"version": d["version"] + 1, "records": {**d["records"], **changed}})

    def records(self) -> list[dict[str, Any]]:
        return list(self.document.data["records"].values())

    async def write(self, record: dict[str, Any]) -> None:
        def change(data: Doc) -> Doc:
            records = {**data["records"], record["operation_id"]: record}
            if len(records) > MAX_DEPLOYMENT_RECORDS:  # history beyond the newest records is diagnostic only
                oldest = sorted(records, key=lambda k: records[k]["updated_at"])
                for key in oldest[: len(records) - MAX_DEPLOYMENT_RECORDS]:
                    del records[key]
            return {"version": data["version"] + 1, "records": records}

        await self.document.update(change)
        for listener in tuple(self.listeners):
            listener(record)


async def restore_interrupted_migration(hass: HomeAssistant) -> None:
    """A previous release left a backup mid-migration: put every listed document back before loading."""
    backup = Store[Doc](hass, 1, MIGRATION_BACKUP, private=True, atomic_writes=True)
    raw = await backup.async_load()
    if raw is None:
        return
    documents = raw.get("documents") if isinstance(raw, dict) else None
    if not isinstance(documents, dict) or any(v is not None and not isinstance(v, str) for v in documents.values()):
        raise StorageError("Effect Studio migration backup is malformed")
    for key, text in documents.items():
        path = hass.config.path(STORAGE_DIR, key)
        if text is None:
            await hass.async_add_executor_job(_remove, path)
        else:
            await hass.async_add_executor_job(write_utf8_file_atomic, path, text, True)
        get_internal_store_manager(hass).async_invalidate(key)
    await Store[Doc](hass, 1, LEGACY_DRAFTS).async_remove()
    await backup.async_remove()


def _remove(path: str) -> None:
    with suppress(FileNotFoundError):
        Path(path).unlink()
