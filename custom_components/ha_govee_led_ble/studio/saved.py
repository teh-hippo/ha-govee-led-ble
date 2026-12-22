"""Saved effects, naming and compatibility with each configured light."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from ..const import DOMAIN, EFFECT_CATEGORIES, EFFECT_CUSTOM, EFFECT_OFF
from ..effect_names import entries, normalise, reserved_template_names
from ..effects import grouped
from ..effects.compiler import compile_content, content_route
from ..effects.content import EffectError, Item
from ..models.vocab import Model
from .store import Library

EDITOR_EXTENSION_KEY = f"{DOMAIN}.editor"
ACTIVATION_MATCH = "activation_match"


class SourceKind(StrEnum):
    SAVED_EFFECT = "saved_effect"
    SNAPSHOT = "snapshot"


def loaded_entry(hass: HomeAssistant, entry_id: str) -> ConfigEntry | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry


class SavedNameError(EffectError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class SavedEffects:
    def __init__(self, hass: HomeAssistant, library: Library) -> None:
        self.hass = hass
        self.library = library
        # Per entry: the library generation, the identity's model and each saved item's compatibility.
        self._compatible: dict[str, tuple[int, Model, dict[str, dict[str, Any]]]] = {}

    def forget_entry(self, entry_id: str) -> None:
        self._compatible.pop(entry_id, None)

    def matching_item(self, active: Mapping[str, Any]) -> dict[str, Any] | None:
        """Match the applied revision without parsing documents on state writes."""
        stored = self.library.document.data["items"].get(active.get("item_id"))
        if not isinstance(stored, dict) or active.get("content_hash") is None:
            return None
        if stored.get("version") != active.get("item_version") or stored.get("content_hash") != active["content_hash"]:
            return None
        return stored

    def summary(self, item: Item) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "id": item.id,
            "version": item.version,
            "updated_at": item.updated_at,
            "name": item.name,
            "kind": item.kind,
            "content_hash": item.content_hash,
            "origin": item.origin,
        }
        template = item.content.get("template")
        if isinstance(template, dict):
            summary["template"] = template
        return summary

    def library_payload(self) -> dict[str, Any]:
        return {"generation": self.library.generation, "items": [self.summary(i) for i in self.library.items()]}

    def name_status(self, name: str, excluding: str | None = None) -> tuple[str, Item | None]:
        key = normalise(name)
        if key in _reserved_names(self.hass):
            return "reserved", None
        matches = [item for item in self.library.items() if normalise(item.name) == key]
        conflict = next((item for item in matches if item.id != excluding), None)
        if conflict is not None:
            return "saved", conflict
        return ("same_item" if matches else "available"), None

    def _check_name(self, name: str, excluding: str | None = None, previous: str | None = None) -> None:
        kind, _item = self.name_status(name, excluding)
        if kind == "reserved" and (previous is None or normalise(previous) != normalise(name)):
            raise SavedNameError("reserved_name", f"{name!r} is reserved for a built-in effect")
        if kind == "saved":
            raise SavedNameError("name_conflict", f"another saved effect is named {name!r}")

    async def create(self, name: str, content: dict[str, Any], labels: list[int] | None) -> Item:
        self._check_name(name)
        item = Item.new(name, grouped.materialise(content))
        item = replace(item, extensions=_labels(item, {}, labels))
        await self.library.put(item, new=True, check=lambda: self._check_name(name))
        return item

    async def update(
        self, item_id: str, name: str, content: dict[str, Any], version: int, updated_at: str, labels: list[int] | None
    ) -> Item:
        current = self.library.expect(item_id, version, updated_at)
        self._check_name(name, item_id, current.name)
        draft = Item.new(name, grouped.materialise(content))
        item = Item(
            id=current.id,
            version=current.version + 1,
            updated_at=_after(current.updated_at),
            name=name,
            content=draft.content,
            origin=current.origin,
            target_hint=current.target_hint,
            extensions=_labels(draft, current.extensions, labels),
        )

        def check() -> None:
            self.library.expect(item_id, version, updated_at)
            self._check_name(name, item_id, current.name)

        await self.library.put(item, new=False, check=check)
        return item

    async def delete(self, item_id: str, version: int, updated_at: str) -> None:
        await self.library.delete(item_id, lambda: self.library.expect(item_id, version, updated_at))

    def compatibility(self, entry: ConfigEntry, item: Item) -> dict[str, Any]:
        """Whether this lamp's identity runs the item: it compiles, and the lamp's rules build every frame."""
        coordinator = entry.runtime_data
        try:
            content = item.content
            route = content_route(coordinator.resolved, content)
            diy_code = route.destination_range[0] if route is not None and route.destination_range is not None else None
            coordinator.device.check(compile_content(coordinator.resolved, content, diy_code).intent)
        except (EffectError, KeyError, TypeError, ValueError) as err:
            return {"state": "incompatible", "reasons": [str(err)], "version": item.version}
        return {"state": "compatible", "reasons": [], "version": item.version}

    def compatibilities(self, entry: ConfigEntry) -> dict[str, dict[str, Any]]:
        """Every saved item's compatibility with this lamp, compiled once per library generation and identity."""
        model, generation = entry.runtime_data.resolved, self.library.generation
        cached = self._compatible.get(entry.entry_id)
        if cached is None or cached[0] != generation or cached[1] is not model:
            items = {item.id: self.compatibility(entry, item) for item in self.library.items()}
            cached = self._compatible[entry.entry_id] = (generation, model, items)
        return cached[2]

    def compatible_items(self, entry: ConfigEntry) -> list[Item]:
        """Saved items this entry's model can run."""
        compatible = self.compatibilities(entry)
        return [item for item in self.library.items() if compatible[item.id]["state"] == "compatible"]

    def selectable_items(self, entry: ConfigEntry) -> list[Item]:
        return [
            item
            for item in self.compatible_items(entry)
            if (route := content_route(entry.runtime_data.resolved, item.content)) is None
            or route.destination_range is None
        ]

    def saved_item(self, entry: ConfigEntry, name: str | None, item_id: str | None) -> Item | None:
        """A saved item by its id, or by its name among those this light runs."""
        if name is not None:
            named = [i for i in self.compatible_items(entry) if normalise(i.name) == normalise(name)]
            return named[0] if len(named) == 1 else None
        return next((i for i in self.library.items() if i.id == str(item_id).lower()), None)


def _reserved_names(hass: HomeAssistant) -> frozenset[str]:
    names = {normalise(EFFECT_OFF), normalise(EFFECT_CUSTOM)}
    models = (
        entry.runtime_data.resolved
        for entry in hass.config_entries.async_entries(DOMAIN)
        if loaded_entry(hass, entry.entry_id) is not None
    )
    for model in models:
        names |= reserved_template_names(model)
        for entry in entries(model, frozenset(EFFECT_CATEGORIES), prefix=False):
            names |= entry.aliases
    return frozenset(names)


def _labels(item: Item, existing: dict[str, Any], labels: list[int] | None) -> dict[str, Any]:
    extensions = {k: v for k, v in existing.items() if k != EDITOR_EXTENSION_KEY}
    if labels is None:
        return extensions
    layers = item.content.get("layers")
    if not isinstance(layers, list) or len(labels) != len(layers) or len(set(labels)) != len(labels):
        raise EffectError("layer labels must be unique and match the layer count")
    return {**extensions, EDITOR_EXTENSION_KEY: {"layer_labels": labels}}


def _after(previous: str) -> str:
    current = datetime.fromisoformat(previous)
    stamp = datetime.now(UTC)
    return (stamp if stamp > current else current + timedelta(microseconds=1)).isoformat()
