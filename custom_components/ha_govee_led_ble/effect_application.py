"""Home Assistant-neutral Effect Studio application use cases."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from .const import ModelProfile
from .coordinator import GoveeBLECoordinator
from .effect_compiler import CompatibilityState, compatibility, pending_music_geometry
from .effect_deployments import DeploymentRecord, EffectDeploymentRepository
from .effect_domain import (
    EffectContent,
    EffectValidationError,
    JsonValue,
    LayeredEffect,
    LayeredScene,
    LibraryItem,
    Origin,
    RetainedSceneEffect,
    effect_content_from_dict,
)
from .effect_identity import EffectDeviceCache
from .effect_limits import MAX_JSON_COLLECTION_ITEMS
from .effect_runtime import EffectDeploymentEngine
from .effect_selector import (
    SavedEffectNameStatus,
    classify_saved_effect_name,
    normalise_effect_name,
    validate_saved_effect_name,
)
from .effect_storage import (
    EffectLibraryRepository,
    EffectVersionConflictError,
    LibrarySnapshot,
)
from .effect_user_state import EffectUserState, EffectUserStateRepository


@dataclass(frozen=True, slots=True)
class LibraryMutation:
    item: LibraryItem
    snapshot: LibrarySnapshot


EDITOR_EXTENSION_KEY = "ha_govee_led_ble.editor"
MAX_EDITOR_LAYER_LABEL = 0xFF


def effect_compatibility_payload(
    item: LibraryItem, model: str, profile: ModelProfile, presentation: ModelProfile | None = None
) -> dict[str, Any]:
    from .effect_domain import BuiltinScene, PaletteScene
    from .scenes import resolve_scene_target

    result = compatibility(item, model, profile=profile)
    if (
        result.state is CompatibilityState.INCOMPATIBLE
        and profile.physical_ic_count is None
        and presentation is not None
    ):
        result = pending_music_geometry(item, model, presentation) or result
    payload: dict[str, Any] = {
        "version": item.version,
        "state": result.state.value,
        "reasons": list(result.reasons),
    }
    if isinstance(item.content, BuiltinScene | PaletteScene | LayeredScene):
        resolved = resolve_scene_target(model, item.content.template)
        if resolved is not None:
            payload["template"] = {
                "sku": model,
                "scene_id": resolved[1].scene_id,
                "effect_id": resolved[1].effect_id,
                "catalogue_schema_version": item.content.template.catalogue_schema_version,
            }
    return payload


@dataclass(slots=True)
class EffectStudioApplication:
    library: EffectLibraryRepository
    deployments: EffectDeploymentRepository
    user_state: EffectUserStateRepository
    device_cache: EffectDeviceCache | None = None
    _library_condition: asyncio.Condition = field(default_factory=asyncio.Condition, init=False, repr=False)
    _applying_items: dict[UUID, int] = field(default_factory=dict, init=False, repr=False)
    _target_cache: dict[str, tuple[tuple[int, ModelProfile, ModelProfile | None], dict[str, Any]]] = field(
        default_factory=dict, init=False, repr=False
    )
    _target_library: LibrarySnapshot | None = field(default=None, init=False, repr=False)

    def library_snapshot(self) -> LibrarySnapshot:
        return self.library.snapshot()

    def target_compatibilities(
        self, model: str, profile: ModelProfile, presentation: ModelProfile | None = None
    ) -> dict[str, Any]:
        generation = self.library.generation
        key = generation, profile, presentation
        cached = self._target_cache.get(model)
        if cached is not None and cached[0] == key:
            return cached[1]
        if self._target_library is None or self._target_library.generation != generation:
            self._target_library = self.library_snapshot()
        snapshot = self._target_library
        results = {
            str(item.id): effect_compatibility_payload(item, model, profile, presentation) for item in snapshot.items
        }
        self._target_cache[model] = (key, results)
        return results

    def subscribe_library(
        self,
        listener: Callable[[LibrarySnapshot], None],
    ) -> Callable[[], None]:
        return self.library.subscribe(listener)

    def get_saved_effect(self, item_id: str) -> LibraryItem:
        return self.library.get(UUID(item_id))

    def saved_effect_name_status(
        self,
        name: str,
        *,
        excluding_item_id: str | None = None,
    ) -> SavedEffectNameStatus:
        return classify_saved_effect_name(
            name,
            self.library_snapshot().items,
            excluding_item_id=UUID(excluding_item_id) if excluding_item_id is not None else None,
        )

    async def async_apply_saved_effect(
        self,
        engine: EffectDeploymentEngine,
        coordinator: GoveeBLECoordinator,
        *,
        item_id: str,
        config_entry_id: str,
        updated_at: str,
        operation_id: UUID | None = None,
        expected_version: int | None = None,
        diy_code: int | None = None,
    ) -> DeploymentRecord:
        async with self.saved_effect_for_apply(
            item_id,
            expected_version=expected_version,
        ) as item:
            kwargs: dict[str, Any] = {
                "config_entry_id": config_entry_id,
                "updated_at": updated_at,
                "operation_id": operation_id,
            }
            if diy_code is not None:
                kwargs["diy_code"] = diy_code
            return await engine.async_apply_saved(coordinator, item, **kwargs)

    @asynccontextmanager
    async def _mutating_item(self, item_id: UUID) -> AsyncIterator[None]:
        async with self._library_condition:
            await self._library_condition.wait_for(lambda: item_id not in self._applying_items)
            yield

    @asynccontextmanager
    async def saved_effect_for_apply(
        self,
        item_id: str,
        *,
        expected_version: int | None = None,
    ) -> AsyncIterator[LibraryItem]:
        async with self._library_condition:
            item = self.get_saved_effect(item_id)
            if expected_version is not None and item.version != expected_version:
                raise EffectVersionConflictError(item.version)
            self._applying_items[item.id] = self._applying_items.get(item.id, 0) + 1
        try:
            yield item
        finally:
            async with self._library_condition:
                remaining = self._applying_items[item.id] - 1
                if remaining:
                    self._applying_items[item.id] = remaining
                else:
                    del self._applying_items[item.id]
                    self._library_condition.notify_all()

    async def async_create_library_item(
        self,
        *,
        name: str,
        content: Mapping[str, Any],
        layer_labels: Sequence[int] | None = None,
    ) -> LibraryMutation:
        async with self._library_condition:
            item = self.new_authored_item(name=name, content=content, layer_labels=layer_labels)
            validate_saved_effect_name(item.name, self.library_snapshot().items)
            snapshot = await self.library.async_create(item)
            return LibraryMutation(item, snapshot)

    async def async_update_library_item(
        self,
        *,
        item_id: str,
        name: str,
        content: Mapping[str, Any],
        expected_version: int,
        expected_updated_at: str,
        layer_labels: Sequence[int] | None = None,
    ) -> LibraryMutation:
        async with self._mutating_item(UUID(item_id)):
            current = self.get_saved_effect(item_id)
            authored_content = _authored_content_from_dict(content)
            item = replace(
                current,
                version=current.version + 1,
                updated_at=_next_updated_at(current.updated_at),
                name=name,
                content=authored_content,
                content_hash="",
                extensions=_extensions_with_layer_labels(current.extensions, authored_content, layer_labels),
            )
            validate_saved_effect_name(
                item.name,
                self.library_snapshot().items,
                excluding_item_id=item.id,
                allow_reserved=normalise_effect_name(item.name) == normalise_effect_name(current.name),
            )
            snapshot = await self.library.async_update(
                item,
                expected_version=expected_version,
                expected_updated_at=expected_updated_at,
            )
            return LibraryMutation(item, snapshot)

    async def async_overwrite_library_item(
        self,
        *,
        target_item_id: str,
        name: str,
        content: Mapping[str, Any],
        expected_version: int,
        expected_updated_at: str,
        layer_labels: Sequence[int] | None = None,
    ) -> LibraryMutation:
        resolved_item_id = UUID(target_item_id)
        async with self._mutating_item(resolved_item_id):
            target = self.library.assert_write_token(
                resolved_item_id,
                expected_version=expected_version,
                expected_updated_at=expected_updated_at,
            )
            authored_content = _authored_content_from_dict(content)
            validate_saved_effect_name(
                name,
                self.library_snapshot().items,
                excluding_item_id=target.id,
                allow_reserved=normalise_effect_name(name) == normalise_effect_name(target.name),
            )
            item = replace(
                target,
                version=target.version + 1,
                updated_at=_next_updated_at(target.updated_at),
                name=name,
                content=authored_content,
                content_hash="",
                extensions=_extensions_with_layer_labels(target.extensions, authored_content, layer_labels),
            )
            snapshot = await self.library.async_update(
                item,
                expected_version=expected_version,
                expected_updated_at=expected_updated_at,
            )
            return LibraryMutation(item, snapshot)

    async def async_delete_library_item(
        self,
        *,
        item_id: str,
        expected_version: int,
        expected_updated_at: str,
    ) -> LibrarySnapshot:
        resolved_item_id = UUID(item_id)
        async with self._mutating_item(resolved_item_id):
            item = self.library.assert_write_token(
                resolved_item_id,
                expected_version=expected_version,
                expected_updated_at=expected_updated_at,
            )
            detachment = await self.deployments.async_detach_item(resolved_item_id)
            deleted = False
            try:
                snapshot = await self.library.async_delete(
                    resolved_item_id,
                    expected_version=expected_version,
                    expected_updated_at=expected_updated_at,
                )
                deleted = True
                if self.device_cache is not None:
                    self.device_cache.detach_item(resolved_item_id)
                return snapshot
            finally:
                if not deleted:
                    await self.deployments.async_reattach_item(
                        detachment,
                        item_id=resolved_item_id,
                        item_version=item.version,
                    )

    def get_user_state(self, owner_id: str) -> EffectUserState:
        return self.user_state.get(owner_id)

    def update_user_state(
        self,
        owner_id: str,
        *,
        selected_config_entry_id: str | None,
        navigation: Mapping[str, JsonValue],
    ) -> EffectUserState:
        current = self.user_state.get(owner_id)
        updated = EffectUserState(
            owner_id=current.owner_id,
            recent_colours=current.recent_colours,
            selected_config_entry_id=selected_config_entry_id,
            navigation=navigation,
        )
        self.user_state.set(updated)
        return updated

    @staticmethod
    def new_authored_item(
        *,
        name: str,
        content: Mapping[str, Any],
        origin: Origin | None = None,
        layer_labels: Sequence[int] | None = None,
    ) -> LibraryItem:
        authored_content = _authored_content_from_dict(content)
        return LibraryItem.new(
            name,
            authored_content,
            origin=origin,
            extensions=_extensions_with_layer_labels({}, authored_content, layer_labels),
        )


def _authored_content_from_dict(raw: Mapping[str, Any]) -> EffectContent:
    content = effect_content_from_dict(raw)
    layered = content.effect if isinstance(content, RetainedSceneEffect | LayeredScene) else content
    if not isinstance(layered, LayeredEffect):
        return content
    if not layered.layers:
        raise EffectValidationError("Advanced effect must contain at least one layer")
    for index, layer in enumerate(layered.layers, start=1):
        if not layer.brightness_patterns:
            raise EffectValidationError(f"Advanced effect layer {index} must contain at least one brightness pattern")
    return content


def _extensions_with_layer_labels(
    existing: Mapping[str, JsonValue],
    content: EffectContent,
    layer_labels: Sequence[int] | None,
) -> dict[str, JsonValue]:
    extensions = dict(existing)
    if layer_labels is None:
        extensions.pop(EDITOR_EXTENSION_KEY, None)
        return extensions
    layered = content.effect if isinstance(content, RetainedSceneEffect | LayeredScene) else content
    if not isinstance(layered, LayeredEffect):
        raise EffectValidationError("layer labels require layered editor content")
    if len(layer_labels) > MAX_JSON_COLLECTION_ITEMS:
        raise EffectValidationError(f"layer labels must not exceed {MAX_JSON_COLLECTION_ITEMS} items")
    labels: list[int] = []
    for label in layer_labels:
        if not isinstance(label, int) or isinstance(label, bool) or not 1 <= label <= MAX_EDITOR_LAYER_LABEL:
            raise EffectValidationError(f"layer labels must be integers from 1 to {MAX_EDITOR_LAYER_LABEL}")
        labels.append(label)
    if len(set(labels)) != len(labels):
        raise EffectValidationError("layer labels must be unique")
    if len(labels) != len(layered.layers):
        raise EffectValidationError("layer labels must match the layered editor layer count")
    extensions[EDITOR_EXTENSION_KEY] = {"layer_labels": [cast(JsonValue, label) for label in labels]}
    return extensions


def _next_updated_at(current: str) -> str:
    now = datetime.now(UTC)
    current_time = datetime.fromisoformat(current.replace("Z", "+00:00"))
    if now <= current_time:
        now = current_time + timedelta(microseconds=1)
    return now.isoformat()
