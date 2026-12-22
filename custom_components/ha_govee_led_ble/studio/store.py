"""Effect Studio storage: versioned `storage.Document` records."""

import logging
from collections.abc import Callable
from typing import Any

from ..const import DOMAIN
from ..effects.content import (
    MAX_LIBRARY_ITEMS,
    MAX_SAFE_INTEGER,
    EffectError,
    Item,
)
from ..storage import Doc, Document, Spec, StorageError

_LOGGER = logging.getLogger(__name__)


LIBRARY = f"{DOMAIN}.effect_library"
DEVICE_CACHE = f"{DOMAIN}.effect_device_cache"
USER_STATE = f"{DOMAIN}.effect_user_state"

STORES: dict[str, Spec] = {
    LIBRARY: (2, 4, {"items": {}, "generation": 0}),
    DEVICE_CACHE: (2, 1, {"devices": {}}),
    USER_STATE: (2, 1, {"users": {}}),
}


class ConflictError(StorageError):
    """A write was based on an older version of the item."""


class NotFoundError(StorageError):
    """No such item."""


class LimitError(StorageError):
    """A bounded collection is full."""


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

    async def put(self, item: Item, *, new: bool, check: Callable[[], object] | None = None) -> None:
        """`check` refuses the write against the latest library, after every write queued before it."""

        def change(items: dict[str, Any]) -> dict[str, Any]:
            if check is not None:
                check()
            if new and (item.id in items or len(items) >= MAX_LIBRARY_ITEMS):
                raise LimitError(f"effect library must not exceed {MAX_LIBRARY_ITEMS} items")
            return {**items, item.id: item.to_dict()}

        await self._commit(change)

    async def delete(
        self,
        item_id: str,
        check: Callable[[], object] | None = None,
        *,
        replacements: Callable[[], list[Item]] | None = None,
    ) -> None:
        def change(items: dict[str, Any]) -> dict[str, Any]:
            if check is not None:
                check()
            remaining = {k: v for k, v in items.items() if k != item_id}
            if replacements:
                remaining.update((item.id, item.to_dict()) for item in replacements())
            return remaining

        await self._commit(change)

    async def _commit(self, change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        def apply(data: Doc) -> Doc:
            generation = int(data.get("generation", 0))
            if generation >= MAX_SAFE_INTEGER:
                raise LimitError("effect library generation is exhausted")
            return {"items": change(data["items"]), "generation": generation + 1}

        await self.document.update(apply)
        for listener in tuple(self.listeners):
            listener()
