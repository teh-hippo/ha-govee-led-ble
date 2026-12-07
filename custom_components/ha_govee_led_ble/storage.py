"""Versioned documents the integration keeps in Home Assistant's storage, migrated only through its Store.

Each document loads through its own versioned Store migration; current-version documents are never rewritten on
load.
"""

import asyncio
import copy
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.helpers.storage import STORAGE_DIR, Store, get_internal_store_manager
from homeassistant.util.file import write_utf8_file_atomic

from .const import DOMAIN
from .effects.content import EffectError

_LOGGER = logging.getLogger(__name__)

type Doc = dict[str, Any]
type Migration = Callable[[int, int, Doc], Awaitable[Doc]]
type Spec = tuple[int, int, Migration, Doc]  # version, minor version, migration, empty document

MIGRATION_BACKUP = f"{DOMAIN}.effect_migration_backup"
LEGACY_DRAFTS = f"{DOMAIN}.effect_drafts"
FIRST = (1, 0)


class StorageError(RuntimeError):
    """Stored data cannot be read; what needs it stays off and lights keep working."""


class _Store(Store[Doc]):
    def __init__(self, hass: HomeAssistant, key: str, version: int, minor: int, migrate: Migration) -> None:
        super().__init__(hass, version, key, private=True, atomic_writes=True, minor_version=minor)
        self._migrate = migrate

    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: Doc) -> Doc:
        try:
            return await self._migrate(old_major_version, old_minor_version, old_data)
        except (EffectError, KeyError, TypeError, AttributeError) as err:
            raise StorageError(f"{self.key} {old_major_version}.{old_minor_version} cannot migrate: {err}") from err


def within(version: tuple[int, int], newest: tuple[int, int]) -> bool:
    """Whether a stored version is `newest` or an earlier minor of the same major."""
    return version[0] == newest[0] and version[1] <= newest[1]


def accept(newest: tuple[int, int], *also: tuple[int, int]) -> Migration:
    """A store whose older versions are read unchanged."""

    async def migrate(major: int, minor: int, data: Doc) -> Doc:
        if any(within((major, minor), version) for version in (newest, *also)):
            return data
        raise StorageError(f"cannot read store version {major}.{minor}")

    return migrate


class Document:
    """One loaded store; `data` is the document as stored."""

    def __init__(self, hass: HomeAssistant, key: str, spec: Spec) -> None:
        version, minor, migrate, self._empty = spec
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


async def async_restore(hass: HomeAssistant) -> bool:
    """Put back what an interrupted migration left behind; False where that fails, so no document loads."""
    try:
        await restore_interrupted_migration(hass)
    except (StorageError, OSError, UnsupportedStorageVersionError) as err:
        _LOGGER.exception("Stored effect data cannot be restored (%s); lights keep working", type(err).__name__)
        return False
    return True


async def restore_interrupted_migration(hass: HomeAssistant) -> None:
    """A migration left a backup behind: put every listed document back before loading."""
    backup = Store[Doc](hass, 1, MIGRATION_BACKUP, private=True, atomic_writes=True)
    raw = await backup.async_load()
    if raw is None:
        return
    documents = raw.get("documents") if isinstance(raw, dict) else None
    if not isinstance(documents, dict) or any(v is not None and not isinstance(v, str) for v in documents.values()):
        raise StorageError("effect migration backup is malformed")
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
