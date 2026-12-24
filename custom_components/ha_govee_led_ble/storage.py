"""Versioned documents in Home Assistant storage."""

import asyncio
import copy
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from homeassistant.util.json import SerializationError

type Doc = dict[str, Any]
type Spec = tuple[int, int, Doc]  # version, minor version, empty document


class StorageError(RuntimeError):
    """Stored data could not be loaded or saved."""


class _Store(Store[Doc]):
    async def _async_write_data(self, data: Doc) -> None:
        try:
            await super()._async_write_data(data)
        except (SerializationError, WriteError, OSError) as err:
            # HA's Store logs and swallows serialization and write errors by default.
            raise StorageError("Stored data could not be saved") from err

    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: Doc) -> Doc:
        del old_data
        # HA otherwise rewrites mismatched minor versions on load.
        raise StorageError(f"{self.key} has unsupported version {old_major_version}.{old_minor_version}")


class Document:
    """One loaded store; `data` is the document as stored."""

    def __init__(self, hass: HomeAssistant, key: str, spec: Spec) -> None:
        version, minor, self._empty = spec
        self.store = _Store(hass, version, key, private=True, atomic_writes=True, minor_version=minor)
        self.data: Doc = {}
        self.lock = asyncio.Lock()

    async def load(self) -> None:
        try:
            stored = await self.store.async_load()
        except (HomeAssistantError, OSError) as err:
            raise StorageError("Stored data could not be loaded") from err
        data = copy.deepcopy(self._empty) if stored is None else stored
        shape = (key for key, value in self._empty.items() if isinstance(value, dict))
        if not isinstance(data, dict) or not all(isinstance(data.get(key), dict) for key in shape):
            raise StorageError(f"{self.store.key} is malformed")
        self.data = data

    async def update(self, change: Callable[[Doc], Doc]) -> Doc:
        """Apply `change` to the latest document and save it; concurrent writers queue, so none is lost."""
        async with self.lock:
            data = change(self.data)
            if data is self.data:
                return data
            await self.store.async_save(data)
            self.data = data
            return data
