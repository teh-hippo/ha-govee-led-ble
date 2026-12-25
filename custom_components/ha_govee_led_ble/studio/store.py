"""Effect Studio storage: versioned `storage.Document` records."""

import logging
from collections import Counter
from collections.abc import Callable, Container, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from ..const import DOMAIN
from ..effects.content import MAX_LIBRARY_ITEMS, MAX_SAFE_INTEGER, Item
from ..models.editing import EffectError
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


@dataclass(frozen=True)
class Destination:
    pool: str
    bounds: tuple[int, int]

    def reserve(self, data: Doc, owner: str, busy: Container[tuple[str, int]]) -> tuple[Doc, int]:
        pools = data.get("assignments", {})
        slots = pools.get(self.pool, {})
        low, high = self.bounds
        if owner in slots and low <= slots[owner] <= high:
            return data, slots[owner]
        used = set(slots.values())
        for number in range(low, high + 1):
            if number not in used and (self.pool, number) not in busy:
                updated = {**pools, self.pool: {**slots, owner: number}}
                return {**data, "assignments": updated}, number
        raise LimitError("No free DIY numbers on this light. Delete a saved effect used on this light and try again.")


class Library:
    """Saved effects, keyed by id, with a generation that every write advances."""

    def __init__(self, document: Document) -> None:
        self.document = document
        self.listeners: set[Callable[[], None]] = set()
        self.uploading: Counter[tuple[str, int]] = Counter()
        self._parsed: tuple[dict[str, Any], dict[str, Item]] | None = None  # every write replaces the stored dict

    @contextmanager
    def upload(self, pin: tuple[str, int] | None) -> Iterator[None]:
        """Apply may pin the same number while it waits for Live to drain."""
        if pin is None:
            yield
            return
        self.uploading[pin] += 1
        try:
            yield
        finally:
            self.uploading[pin] -= 1
            if not self.uploading[pin]:
                del self.uploading[pin]

    def validate(self) -> None:
        items = self.document.data["items"]
        pools = self.document.data.get("assignments", {})
        if not isinstance(pools, dict):
            raise StorageError("invalid effect assignments")
        for slots in pools.values():
            if (
                not isinstance(slots, dict)
                or any(owner != "draft" and owner not in items for owner in slots)
                or any(type(number) is not int or number < 0 for number in slots.values())
                or len(set(slots.values())) != len(slots)
            ):
                raise StorageError("invalid effect assignment")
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

    async def reserve(self, destination: Destination, item_id: str | None, version: int | None) -> int:
        number: int

        def change(data: Doc) -> Doc:
            nonlocal number
            if item_id is not None and self.get(item_id).version != version:
                raise ConflictError("The saved effect changed. Reload it before applying.")
            updated, number = destination.reserve(data, item_id or "draft", self.uploading)
            return updated

        await self.document.update(change)
        return number

    async def put(
        self,
        item: Item,
        *,
        new: bool,
        check: Callable[[], object] | None = None,
        destination: Destination | None = None,
    ) -> None:
        """`check` refuses the write against the latest library, after every write queued before it."""

        def change(items: dict[str, Any]) -> dict[str, Any]:
            if check is not None:
                check()
            if new and (item.id in items or len(items) >= MAX_LIBRARY_ITEMS):
                raise LimitError(f"effect library must not exceed {MAX_LIBRARY_ITEMS} items")
            return {**items, item.id: item.to_dict()}

        await self._commit(change, destination=destination, owner=item.id)

    async def delete(
        self,
        item_id: str,
        check: Callable[[], object] | None = None,
        *,
        replacements: Callable[[], list[Item]] | None = None,
    ) -> None:
        def change(items: dict[str, Any]) -> dict[str, Any]:
            pools = self.document.data.get("assignments", {})
            if any(pools.get(pool, {}).get(item_id) == number for pool, number in self.uploading):
                raise ConflictError("Wait for this effect to finish uploading before deleting it.")
            if check is not None:
                check()
            remaining = {k: v for k, v in items.items() if k != item_id}
            if replacements:
                remaining.update((item.id, item.to_dict()) for item in replacements())
            return remaining

        await self._commit(change, deleted=item_id)

    async def _commit(
        self,
        change: Callable[[dict[str, Any]], dict[str, Any]],
        *,
        destination: Destination | None = None,
        owner: str = "",
        deleted: str | None = None,
    ) -> None:
        def apply(data: Doc) -> Doc:
            generation = int(data.get("generation", 0))
            if generation >= MAX_SAFE_INTEGER:
                raise LimitError("effect library generation is exhausted")
            updated = {**data, "items": change(data["items"]), "generation": generation + 1}
            if destination is not None:
                updated, _ = destination.reserve(updated, owner, self.uploading)
            if deleted is not None and "assignments" in data:
                updated["assignments"] = {
                    pool: {key: value for key, value in slots.items() if key != deleted}
                    for pool, slots in data["assignments"].items()
                    if slots.keys() - {deleted}
                }
            return updated

        await self.document.update(apply)
        for listener in tuple(self.listeners):
            listener()
