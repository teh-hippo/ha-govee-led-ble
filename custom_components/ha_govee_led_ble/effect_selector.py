"""Effect projection for Home Assistant light selectors."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import cache
from typing import Literal
from uuid import UUID

from .const import (
    EFFECT_CATEGORIES,
    EFFECT_CATEGORY_ADVANCED,
    EFFECT_CATEGORY_EFFECTS,
    EFFECT_CATEGORY_MULTI_LAYERED,
    EFFECT_CATEGORY_REACTIVE,
    EFFECT_CATEGORY_SCENES,
    EFFECT_CATEGORY_VIDEO,
    EFFECT_FAMILY_MUSIC,
    EFFECT_FAMILY_SCENES,
    EFFECT_FAMILY_VIDEO,
    ModelProfile,
    effect_category_for_content_kind,
    get_profile,
)
from .effect_compiler import CompatibilityState, compatibility
from .effect_content_ids import TYPED_DIY_CONTENT_KINDS
from .effect_domain import EffectValidationError, LayeredEffect, LibraryItem, effect_content_to_dict
from .music_protocol import LEGACY_MUSIC_MODE_SLUGS
from .scenes import MODEL_SCENE_LABELS, MODEL_SCENES, scene_aliases, scene_supported

EFFECT_OFF = "off"
_EFFECT_QUOTE_CHARS = "\"'“”‘’"

EffectSelectorSource = Literal["scene", "video", "music", "saved"]
SavedEffectNameKind = Literal["available", "reserved", "same_item", "saved"]

_CATEGORY_LABELS = {
    EFFECT_CATEGORY_SCENES: "Scene",
    EFFECT_CATEGORY_VIDEO: "Video",
    EFFECT_CATEGORY_EFFECTS: "Effect",
    EFFECT_CATEGORY_MULTI_LAYERED: "Multi-Layered",
    EFFECT_CATEGORY_REACTIVE: "Reactive",
    EFFECT_CATEGORY_ADVANCED: "Advanced",
}
_CATEGORY_ORDER = {category: index for index, category in enumerate(EFFECT_CATEGORIES)}
_LEGACY_FAMILY_CATEGORIES = {
    EFFECT_FAMILY_SCENES: EFFECT_CATEGORY_SCENES,
    EFFECT_FAMILY_MUSIC: EFFECT_CATEGORY_REACTIVE,
    EFFECT_FAMILY_VIDEO: EFFECT_CATEGORY_VIDEO,
}


@dataclass(frozen=True, slots=True)
class EffectSelectorEntry:
    source: EffectSelectorSource
    category: str
    base_label: str
    display_label: str
    value: str
    aliases: frozenset[str]
    item: LibraryItem | None = None


@dataclass(frozen=True, slots=True)
class SavedEffectNameStatus:
    kind: SavedEffectNameKind
    item: LibraryItem | None = None


class ReservedEffectNameError(EffectValidationError):
    """A saved effect name is reserved by the selector contract."""


class SavedEffectNameConflictError(EffectValidationError):
    """A saved effect name belongs to another library item."""


@dataclass(frozen=True, slots=True)
class _SelectorCandidate:
    source: EffectSelectorSource
    category: str
    base_label: str
    value: str
    aliases: tuple[str, ...]
    item: LibraryItem | None = None


def normalise_effect_name(effect_name: str) -> str:
    stripped = effect_name.strip().strip(_EFFECT_QUOTE_CHARS).strip()
    return " ".join(stripped.split()).casefold()


def effect_selector_entries(
    model: str,
    categories: frozenset[str],
    items: Iterable[LibraryItem],
    *,
    prefix_effect_names: bool,
    always_include_custom_effects: bool = False,
    active_custom: bool = False,
    native_categories: frozenset[str] | None = None,
    profile: ModelProfile | None = None,
    video_modes: tuple[str, ...] | None = None,
) -> tuple[EffectSelectorEntry, ...]:
    profile = get_profile(model) if profile is None else profile
    native = categories if native_categories is None else native_categories
    legacy_bare_aliases = _legacy_bare_aliases(model, native, profile)
    candidates = _selector_candidates(
        model,
        categories,
        items,
        always_include_custom_effects=always_include_custom_effects,
        native_categories=native_categories,
        profile=profile,
        video_modes=video_modes,
    )
    names_by_candidate = tuple(
        frozenset(normalise_effect_name(name) for name in (candidate.base_label, *candidate.aliases))
        for candidate in candidates
    )
    counts = Counter(name for names in names_by_candidate for name in names)
    category_counts = Counter(
        (name, candidate.category)
        for candidate, names in zip(candidates, names_by_candidate, strict=True)
        for name in names
    )
    counts[normalise_effect_name(EFFECT_OFF)] += 1
    if active_custom:
        counts[normalise_effect_name("Custom")] += 1
    represented_categories = frozenset(candidate.category for candidate in candidates)
    use_prefixes = prefix_effect_names and len(represented_categories) > 1
    projected = _ensure_unique_display_labels(
        tuple(
            _project_candidate(
                candidate,
                use_prefix=use_prefixes,
                collides=any(
                    counts[name] > 1
                    or name in legacy_bare_aliases
                    and (candidate.source == "saved" or legacy_bare_aliases[name] != frozenset({candidate.category}))
                    for name in names
                ),
                same_category_collides=any(category_counts[(name, candidate.category)] > 1 for name in names),
            )
            for candidate, names in zip(candidates, names_by_candidate, strict=True)
        ),
        use_prefix=use_prefixes,
    )
    projected = _preserve_legacy_bare_aliases(projected, legacy_bare_aliases)
    if use_prefixes:
        return tuple(
            sorted(
                projected,
                key=lambda entry: (
                    _CATEGORY_ORDER[entry.category],
                    entry.base_label.casefold(),
                    entry.display_label.casefold(),
                ),
            )
        )
    return tuple(
        sorted(
            projected,
            key=lambda entry: (
                entry.base_label.casefold(),
                _CATEGORY_ORDER[entry.category],
                entry.display_label.casefold(),
            ),
        )
    )


def resolve_effect_selector(
    entries: Iterable[EffectSelectorEntry],
    effect_name: str,
) -> EffectSelectorEntry | None:
    key = normalise_effect_name(effect_name)
    display_matches = [entry for entry in entries if normalise_effect_name(entry.display_label) == key]
    if len(display_matches) > 1:
        raise EffectValidationError(f"effect name {effect_name!r} is ambiguous")
    if display_matches:
        return display_matches[0]
    matches = [entry for entry in entries if key in entry.aliases]
    if len(matches) > 1:
        raise EffectValidationError(f"effect name {effect_name!r} is ambiguous")
    return matches[0] if matches else None


def validate_saved_effect_name(
    name: str,
    items: Iterable[LibraryItem],
    *,
    excluding_item_id: UUID | None = None,
    allow_reserved: bool = False,
) -> None:
    key = normalise_effect_name(name)
    if not allow_reserved and key in _reserved_effect_names():
        raise ReservedEffectNameError(f"effect name {name!r} is reserved by Home Assistant")
    if any(item.id != excluding_item_id and normalise_effect_name(item.name) == key for item in items):
        raise SavedEffectNameConflictError(f"effect name {name!r} is already in use")


def classify_saved_effect_name(
    name: str,
    items: Iterable[LibraryItem],
    *,
    excluding_item_id: UUID | None = None,
) -> SavedEffectNameStatus:
    key = normalise_effect_name(name)
    if key in _reserved_effect_names():
        return SavedEffectNameStatus("reserved")
    matches = tuple(item for item in items if normalise_effect_name(item.name) == key)
    conflicting = next((item for item in matches if item.id != excluding_item_id), None)
    if conflicting is not None:
        return SavedEffectNameStatus("saved", conflicting)
    if excluding_item_id is not None and any(item.id == excluding_item_id for item in matches):
        return SavedEffectNameStatus("same_item")
    return SavedEffectNameStatus("available")


def compatible_saved_effects(
    items: Iterable[LibraryItem],
    model: str,
    *,
    profile: ModelProfile | None = None,
) -> tuple[LibraryItem, ...]:
    compatible = [
        item for item in items if compatibility(item, model, profile=profile).state is CompatibilityState.COMPATIBLE
    ]
    counts = Counter(normalise_effect_name(item.name) for item in compatible)
    return tuple(
        sorted(
            (item for item in compatible if counts[normalise_effect_name(item.name)] == 1),
            key=lambda item: item.name.casefold(),
        )
    )


def saved_effect_visible(
    item: LibraryItem,
    model: str,
    categories: frozenset[str],
    *,
    profile: ModelProfile,
    always_include_custom_effects: bool = False,
) -> bool:
    category = _saved_effect_category(item, model, profile=profile)
    return category is not None and (category in categories or always_include_custom_effects)


def _saved_effect_category(
    item: LibraryItem,
    model: str,
    *,
    profile: ModelProfile,
) -> str | None:
    kind = str(effect_content_to_dict(item.content).get("kind"))
    category = effect_category_for_content_kind(kind)
    if category is None:
        return None
    if category != EFFECT_CATEGORY_ADVANCED or profile.supports_advanced_effects:
        return category
    content = item.content
    if not isinstance(content, LayeredEffect) or content.native_diy is None:
        return category
    from .effect_catalogue import scene_activated_native_diy_selector

    return (
        EFFECT_CATEGORY_EFFECTS
        if scene_activated_native_diy_selector(model, content.native_diy, profile=profile) is not None
        else category
    )


def _selector_candidates(
    model: str,
    categories: frozenset[str],
    items: Iterable[LibraryItem],
    *,
    always_include_custom_effects: bool = False,
    native_categories: frozenset[str] | None = None,
    profile: ModelProfile | None = None,
    video_modes: tuple[str, ...] | None = None,
) -> tuple[_SelectorCandidate, ...]:
    candidates: list[_SelectorCandidate] = []
    profile = get_profile(model) if profile is None else profile
    native = categories if native_categories is None else native_categories
    if EFFECT_CATEGORY_SCENES in native and profile.supports_scenes:
        candidates.extend(
            _SelectorCandidate(
                source="scene",
                category=EFFECT_CATEGORY_SCENES,
                base_label=label,
                value=key,
                aliases=(key, *_legacy_scene_selector_aliases(model, key)),
            )
            for key, label in MODEL_SCENE_LABELS[model].items()
            if scene_supported(MODEL_SCENES[model][key], profile)
        )
    if EFFECT_CATEGORY_VIDEO in native and profile.supports_video_mode:
        candidates.extend(
            _SelectorCandidate(
                source="video",
                category=EFFECT_CATEGORY_VIDEO,
                base_label=mode.replace("_", " ").title(),
                value=mode,
                aliases=(f"Video: {mode.replace('_', ' ').title()}",),
            )
            for mode in profile.video_modes
            if video_modes is None or mode in video_modes
        )
    if EFFECT_CATEGORY_REACTIVE in native:
        occupied_labels = frozenset(
            normalise_effect_name(label)
            for label in (
                *(candidate.base_label for candidate in candidates),
                *(slug.replace("_", " ").title() for slug in profile.music_modes),
            )
        )
        candidates.extend(
            _SelectorCandidate(
                source="music",
                category=EFFECT_CATEGORY_REACTIVE,
                base_label=_native_base_label(f"Music: {slug.replace('_', ' ').title()}"),
                value=slug,
                aliases=(
                    f"Music: {slug.replace('_', ' ').title()}",
                    *_legacy_music_selector_aliases(model, slug, occupied_labels),
                ),
            )
            for slug in profile.music_modes
        )
    candidates.extend(
        _SelectorCandidate(
            source="saved",
            category=category,
            base_label=item.name,
            value=str(item.id),
            aliases=(),
            item=item,
        )
        for item in compatible_saved_effects(items, model, profile=profile)
        if str(effect_content_to_dict(item.content).get("kind")) not in TYPED_DIY_CONTENT_KINDS
        and (category := _saved_effect_category(item, model, profile=profile)) is not None
        and saved_effect_visible(
            item,
            model,
            categories,
            profile=profile,
            always_include_custom_effects=always_include_custom_effects,
        )
    )
    return tuple(candidates)


def _legacy_music_selector_aliases(
    model: str,
    slug: str,
    occupied_labels: frozenset[str],
) -> tuple[str, ...]:
    aliases: list[str] = []
    for legacy, current in LEGACY_MUSIC_MODE_SLUGS.get(model, {}).items():
        if current != slug:
            continue
        label = legacy.replace("_", " ").title()
        aliases.extend(
            (
                f"Music: {label}",
                f"{label} [Reactive]",
                f"Reactive: {label}",
            )
        )
        normalised_label = normalise_effect_name(label)
        if normalised_label not in occupied_labels:
            aliases.append(label)
            normalised_slug = normalise_effect_name(legacy)
            if normalised_slug != normalised_label and normalised_slug not in occupied_labels:
                aliases.append(legacy)
    return tuple(aliases)


def _legacy_scene_selector_aliases(model: str, scene_key: str) -> tuple[str, ...]:
    legacy_model = get_profile(model).legacy_scene_catalogue_sku
    legacy_labels = MODEL_SCENE_LABELS.get(legacy_model or "", {})
    aliases: list[str] = []
    for alias in scene_aliases(model, scene_key):
        label = legacy_labels.get(alias, alias)
        aliases.extend(
            (
                alias,
                label,
                f"Scene: {label}",
                f"{label} [Scene]",
                f"Scene: {label} [Built-in]",
                f"{label} [Scene, Built-in]",
            )
        )
    return tuple(aliases)


def _project_candidate(
    candidate: _SelectorCandidate,
    *,
    use_prefix: bool,
    collides: bool,
    same_category_collides: bool,
) -> EffectSelectorEntry:
    category_label = _CATEGORY_LABELS[candidate.category]
    prefixed = f"{category_label}: {candidate.base_label}"
    suffixed = f"{candidate.base_label} [{category_label}]"
    source_label = "Saved" if candidate.source == "saved" else "Built-in"
    if same_category_collides:
        display_label = (
            f"{prefixed} [{source_label}]"
            if use_prefix
            else f"{candidate.base_label} [{category_label}, {source_label}]"
        )
    else:
        display_label = prefixed if use_prefix else suffixed if collides else candidate.base_label
    raw_aliases = (
        display_label,
        prefixed,
        suffixed,
        *candidate.aliases,
    )
    aliases = frozenset(
        normalise_effect_name(alias)
        for alias in (
            *(
                ()
                if candidate.source == "saved" and normalise_effect_name(candidate.base_label) == EFFECT_OFF
                else (candidate.base_label,)
            ),
            *raw_aliases,
        )
    )
    return EffectSelectorEntry(
        source=candidate.source,
        category=candidate.category,
        base_label=candidate.base_label,
        display_label=display_label,
        value=candidate.value,
        aliases=aliases,
        item=candidate.item,
    )


def _native_base_label(label: str) -> str:
    return label.split(": ", 1)[1] if ": " in label else label


def _ensure_unique_display_labels(
    entries: tuple[EffectSelectorEntry, ...],
    *,
    use_prefix: bool,
) -> tuple[EffectSelectorEntry, ...]:
    projected = entries
    qualification_round = 0
    while True:
        counts = Counter(normalise_effect_name(entry.display_label) for entry in projected)
        if all(count == 1 for count in counts.values()):
            return projected
        include_identity = qualification_round > 0
        projected = tuple(
            (
                _with_display_label(
                    entry,
                    (
                        _source_qualified_label(
                            entry,
                            use_prefix=use_prefix,
                            include_identity=include_identity,
                        )
                        + (f" [{qualification_round}]" if qualification_round > 1 else "")
                    ),
                )
                if counts[normalise_effect_name(entry.display_label)] > 1
                else entry
            )
            for entry in projected
        )
        qualification_round += 1


def _with_display_label(
    entry: EffectSelectorEntry,
    display_label: str,
) -> EffectSelectorEntry:
    return replace(
        entry,
        display_label=display_label,
        aliases=entry.aliases | {normalise_effect_name(display_label)},
    )


def _legacy_bare_aliases(
    model: str,
    native_categories: frozenset[str],
    profile: ModelProfile,
) -> dict[str, frozenset[str]]:
    aliases: dict[str, set[str]] = {}
    for family in profile.legacy_effect_family_defaults:
        category = _LEGACY_FAMILY_CATEGORIES[family]
        if category not in native_categories:
            continue
        labels = (
            MODEL_SCENE_LABELS.get(model, {}).values()
            if category == EFFECT_CATEGORY_SCENES
            else (
                (mode.replace("_", " ").title() for mode in profile.music_modes)
                if category == EFFECT_CATEGORY_REACTIVE
                else (mode.replace("_", " ").title() for mode in profile.video_modes)
            )
        )
        for label in labels:
            aliases.setdefault(normalise_effect_name(label), set()).add(category)
    return {alias: frozenset(categories) for alias, categories in aliases.items()}


def _preserve_legacy_bare_aliases(
    entries: tuple[EffectSelectorEntry, ...],
    legacy_bare_aliases: dict[str, frozenset[str]],
) -> tuple[EffectSelectorEntry, ...]:
    if not legacy_bare_aliases:
        return entries
    return tuple(
        replace(
            entry,
            aliases=frozenset(
                alias
                for alias in entry.aliases
                if alias not in legacy_bare_aliases
                or entry.source != "saved"
                and legacy_bare_aliases[alias] == frozenset({entry.category})
            ),
        )
        for entry in entries
    )


def _source_qualified_label(
    entry: EffectSelectorEntry,
    *,
    use_prefix: bool,
    include_identity: bool,
) -> str:
    category_label = _CATEGORY_LABELS[entry.category]
    source_label = "Saved" if entry.source == "saved" else "Built-in"
    identity = (
        f", {str(entry.item.id)[:8]}"
        if include_identity and entry.item is not None
        else f", {entry.source}:{entry.value}"
        if include_identity
        else ""
    )
    return (
        f"{category_label}: {entry.base_label} [{source_label}{identity}]"
        if use_prefix
        else f"{entry.base_label} [{category_label}, {source_label}{identity}]"
    )


@cache
def _reserved_effect_names() -> frozenset[str]:
    names = {normalise_effect_name(EFFECT_OFF), normalise_effect_name("Custom")}
    for model in MODEL_SCENE_LABELS:
        candidates = _selector_candidates(model, frozenset(EFFECT_CATEGORIES), ())
        for candidate in candidates:
            entry = _project_candidate(
                candidate,
                use_prefix=False,
                collides=True,
                same_category_collides=False,
            )
            names.update(entry.aliases)
    return frozenset(names)
