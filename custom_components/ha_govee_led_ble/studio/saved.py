"""Saved effects, naming and compatibility with each configured light."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from ..const import DOMAIN, EFFECT_CATEGORIES, EFFECT_CUSTOM, EFFECT_OFF
from ..effect_names import entries, normalise, reserved_template_names
from ..effects.compiler import Compiled, compile_content, content_route
from ..effects.content import Item
from ..models.editing import EffectError
from ..models.product import Resolved
from ..models.vocab import EffectKind
from .store import Destination, Library, NotFoundError

EDITOR_EXTENSION_KEY = f"{DOMAIN}.editor"
ACTIVATION_MATCH = "activation_match"
WARM_WHITE = [255, 214, 170]


def _design_ids(content: Mapping[str, Any]) -> list[str]:
    if content.get("kind") != EffectKind.GROUPED:
        return []
    groups = content.get("groups")
    return (
        [group["design_id"] for group in groups if isinstance(group, dict) and isinstance(group.get("design_id"), str)]
        if isinstance(groups, list)
        else []
    )


def _warm_layer(layer: dict[str, Any]) -> dict[str, Any]:
    pixels = [None if pixel is None else WARM_WHITE for pixel in layer["pixels"]]
    text = {"text": {**layer["text"], "colour": WARM_WHITE}} if "text" in layer else {}
    return {**layer, **text, "pixels": pixels}


def _plain_design(group: dict[str, Any]) -> dict[str, Any]:
    """The design as saved, with only its colours turned warm white."""
    child = group["child"]
    if child["kind"] == EffectKind.DRAWING:
        colours: dict[str, Any] = {"layers": [_warm_layer(layer) for layer in child["layers"]]}
    else:
        colours = {
            key: [WARM_WHITE for _ in child[key]]
            for key in ("palette", "secondary")
            if isinstance(child.get(key), list)
        }
    if child.get("background") is not None:
        colours["background"] = WARM_WHITE
    return {"bulbs": group["bulbs"], "name": "Warm white", "child": {**child, **colours}}


@dataclass(frozen=True)
class Keep:
    """The open effect, at the revision its editor holds, that must not change appearance when a design goes."""

    item_id: str
    version: int
    updated_at: str
    model: Resolved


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
        self._compatible: dict[str, tuple[int, Resolved, dict[str, dict[str, Any]]]] = {}

    def forget_entry(self, entry_id: str) -> None:
        self._compatible.pop(entry_id, None)

    def matching_item(self, active: Mapping[str, Any]) -> dict[str, Any] | None:
        """Match the applied revision without parsing documents on state writes."""
        stored = self.library.document.data["items"].get(active.get("item_id"))
        if not isinstance(stored, dict) or active.get("content_hash") is None:
            return None
        if stored.get("version") != active.get("item_version") or stored.get("content_hash") != active["content_hash"]:
            return None
        if self.design_versions(stored["content"]) != active.get("design_versions", {}):
            return None
        return stored

    def design_versions(self, content: Mapping[str, Any]) -> dict[str, int]:
        items = self.library.document.data["items"]
        return {key: items[key]["version"] for key in _design_ids(content) if key in items}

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
        if item.kind == EffectKind.GROUPED:
            summary["design_ids"] = _design_ids(item.content)
        if isinstance(template, dict) and item.kind != EffectKind.LAYERED:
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

    def resolve_designs(self, content: dict[str, Any]) -> dict[str, Any]:
        """Read one library generation. Only drawing and palette leaves can be linked."""
        if content.get("kind") != EffectKind.GROUPED:
            return content
        if not isinstance(content.get("groups"), list):
            raise EffectError("expected bulb groups")
        groups = []
        for group in content["groups"]:
            if not isinstance(group, dict) or not isinstance(group.get("bulbs"), list):
                raise EffectError("expected a bulb selection")
            if "design_id" not in group:
                child = group.get("child")
                if not isinstance(child, dict) or child.get("kind") not in (EffectKind.PALETTE, EffectKind.DRAWING):
                    raise EffectError("expected a palette or drawing")
                groups.append(group)
                continue
            if not isinstance(group["design_id"], str):
                raise EffectError("expected a saved design ID")
            try:
                design = self.library.get(group["design_id"])
            except NotFoundError as err:
                raise EffectError("the linked design was deleted; reload the effect") from err
            if design.kind not in (EffectKind.PALETTE, EffectKind.DRAWING):
                raise EffectError("a saved bulb design must be a palette or drawing")
            groups.append(
                {
                    "bulbs": group["bulbs"],
                    "design_id": design.id,
                    "name": design.name,
                    "child": design.content,
                    "design_version": design.version,
                }
            )
        return {**content, "groups": groups}

    def compile(
        self, model: Resolved, content: dict[str, Any], diy_code: int | None, *, draft: bool = False
    ) -> Compiled:
        return compile_content(model, self._shown(model, content, diy_code), diy_code, draft=draft)

    def _shown(self, model: Resolved, content: dict[str, Any], diy_code: int | None) -> dict[str, Any]:
        """Use the embedded design only when its current revision cannot run on this identity."""
        resolved = self.resolve_designs(content)
        if resolved is not content:
            for saved, current in zip(content["groups"], resolved["groups"], strict=True):
                if "design_id" not in current or "child" not in saved or current["child"] == saved["child"]:
                    continue
                try:
                    compile_content(model, {"kind": EffectKind.GROUPED, "groups": [current]}, diy_code)
                except EffectError:
                    current["child"] = saved["child"]
        return resolved

    def _check_links(self, item: Item) -> None:
        if item.id in _design_ids(item.content):
            raise EffectError("a bulb effect cannot link to itself")
        if item.kind not in (EffectKind.PALETTE, EffectKind.DRAWING) and any(
            item.id in _design_ids(other.content) for other in self.library.items()
        ):
            raise EffectError("a linked design must remain a palette or drawing")
        if self.resolve_designs(item.content) != item.content:
            raise EffectError("a linked design changed; refresh the effect")

    @staticmethod
    def pool(entry: ConfigEntry | None, content: dict[str, Any]) -> Destination | None:
        if entry is None:
            return None
        route = content_route(entry.runtime_data.resolved, content)
        if route is None or route.destination_range is None:
            return None
        if not entry.unique_id:
            raise EffectError("This light has no stable identity.")
        return Destination(f"{entry.unique_id.upper()}/{route.start}", route.destination_range)

    def pin(self, entry: ConfigEntry, content: dict[str, Any], code: int | None) -> tuple[str, int] | None:
        if code is None or (pool := self.pool(entry, content)) is None:
            return None
        return pool.pool, code

    async def destination(
        self, entry: ConfigEntry, content: dict[str, Any], item_id: str | None = None, version: int | None = None
    ) -> int | None:
        if (pool := self.pool(entry, content)) is None:
            return None
        self.compile(entry.runtime_data.resolved, content, pool.bounds[0], draft=item_id is None)
        return await self.library.reserve(pool, item_id, version)

    async def create(
        self, name: str, content: dict[str, Any], labels: list[int] | None, *, entry: ConfigEntry | None = None
    ) -> Item:
        self._check_name(name)
        item = Item.new(name, self.resolve_designs(content))
        item = replace(item, extensions=_labels(item, {}, labels))

        def check() -> None:
            self._check_name(name)
            self._check_links(item)

        await self.library.put(item, new=True, check=check, destination=self.pool(entry, item.content))
        return item

    async def update(
        self,
        item_id: str,
        name: str,
        content: dict[str, Any],
        version: int,
        updated_at: str,
        labels: list[int] | None,
        *,
        entry: ConfigEntry | None = None,
    ) -> Item:
        current = self.library.expect(item_id, version, updated_at)
        self._check_name(name, item_id, current.name)
        draft = Item.new(name, self.resolve_designs(content))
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
            self._check_links(item)

        await self.library.put(item, new=False, check=check, destination=self.pool(entry, item.content))
        return item

    async def delete(self, item_id: str, version: int, updated_at: str, keep: Keep | None = None) -> Item | None:
        """Delete an item, and return the kept effect if its link was replaced by what the design showed."""
        kept: Item | None = None

        def replacements() -> list[Item]:
            nonlocal kept
            changed = []
            for item in self.library.items():
                if item_id not in _design_ids(item.content):
                    continue
                keeping = keep is not None and item.id == keep.item_id
                groups = item.content["groups"]
                shown = groups
                if keep is not None and keeping:
                    self.library.expect(item.id, keep.version, keep.updated_at)
                    route = content_route(keep.model, item.content)
                    code = route.destination_range[0] if route and route.destination_range else None
                    shown = self._shown(keep.model, item.content, code)["groups"]
                groups = [
                    group
                    if group.get("design_id") != item_id
                    else {"bulbs": group["bulbs"], "child": current["child"]}
                    if keeping
                    else _plain_design(group)
                    for group, current in zip(groups, shown, strict=True)
                ]
                changed.append(
                    replace(
                        item,
                        content={**item.content, "groups": groups},
                        content_hash=None,
                        version=item.version + 1,
                        updated_at=_after(item.updated_at),
                    )
                )
                if keeping:
                    kept = changed[-1]
            return changed

        await self.library.delete(
            item_id, lambda: self.library.expect(item_id, version, updated_at), replacements=replacements
        )
        return kept

    def compatibility(self, entry: ConfigEntry, item: Item) -> dict[str, Any]:
        """Whether this lamp's identity runs the item: it compiles, and the lamp's rules build every frame."""
        coordinator = entry.runtime_data
        try:
            content = item.content
            route = content_route(coordinator.resolved, content)
            diy_code = route.destination_range[0] if route is not None and route.destination_range is not None else None
            coordinator.device.check(self.compile(coordinator.resolved, content, diy_code).intent)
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
