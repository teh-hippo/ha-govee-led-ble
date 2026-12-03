"""Effect categories from options, and the effect names the light offers and accepts."""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal

from .const import (
    CONF_EFFECT_CATEGORIES,
    CONF_EFFECT_FAMILIES,
    EFFECT_CATEGORIES,
    EFFECT_OFF,
    FAMILY_CATEGORIES,
)
from .models.catalogue import scenes
from .models.vocab import Cap, Model

_LABELS = {
    "scenes": "Scene",
    "video": "Video",
    "effects": "Effect",
    "multi_layered": "Multi-Layered",
    "reactive": "Reactive",
    "advanced": "Advanced",
}
_ORDER = {category: index for index, category in enumerate(EFFECT_CATEGORIES)}
_QUOTES = "\"'“”‘’"


def supported_categories(model: Model) -> tuple[str, ...]:
    native = {"scenes"} if Cap.SCENE in model.caps else set()
    native |= {"reactive"} if Cap.MUSIC in model.caps else set()
    return tuple(category for category in EFFECT_CATEGORIES if category in native | model.studio_categories)


def categories_from_options(model: Model, options: Mapping[str, Any]) -> frozenset[str]:
    selected = options.get(CONF_EFFECT_CATEGORIES)
    if not isinstance(selected, list | tuple | set | frozenset):
        return frozenset(supported_categories(model))
    return frozenset(str(value) for value in selected) & frozenset(supported_categories(model))


def native_categories(model: Model, options: Mapping[str, Any]) -> frozenset[str]:
    """Categories whose built-in names are listed; legacy `effect_families` applies only without categories."""
    categories = categories_from_options(model, options)
    families = options.get(CONF_EFFECT_FAMILIES)
    if CONF_EFFECT_CATEGORIES in options or not isinstance(families, list | tuple | set | frozenset):
        return categories
    kept = {FAMILY_CATEGORIES[family] for family in map(str, families) if family in FAMILY_CATEGORIES}
    return frozenset(
        category for category in categories if category not in FAMILY_CATEGORIES.values() or category in kept
    )


def normalise(name: str) -> str:
    return " ".join(name.strip().strip(_QUOTES).strip().split()).casefold()


@dataclass(frozen=True)
class Entry:
    source: Literal["scene", "music"]
    category: str
    base_label: str
    display_label: str
    value: str  # catalogue key or music slug
    aliases: frozenset[str]


def entries(model: Model, native: frozenset[str], *, prefix: bool) -> tuple[Entry, ...]:
    """Built-in effect names: catalogue scenes supported by `model`'s scene axis, then music modes."""
    candidates: list[tuple[Literal["scene", "music"], str, str, str, tuple[str, ...]]] = []
    if "scenes" in native and model.scenes is not None and Cap.SCENE in model.caps:
        versions = model.scenes.command_versions
        candidates += [
            ("scene", "scenes", scene.label, key, (key,))
            for key, scene in scenes(model.scenes.catalogue).items()
            if scene.command_version in (versions if scene.scene_type == 2 else {0})
        ]
    if "reactive" in native and model.music is not None and Cap.MUSIC in model.caps:
        for mode in model.music.modes:
            label = mode.slug.replace("_", " ").title()
            candidates.append(("music", "reactive", label, mode.slug, (f"Music: {label}",)))

    names = [frozenset(normalise(name) for name in (label, *aliases)) for _s, _c, label, _v, aliases in candidates]
    counts = Counter(name for group in names for name in group)
    counts[EFFECT_OFF] += 1
    in_category = Counter((name, c[1]) for c, group in zip(candidates, names, strict=True) for name in group)
    use_prefix = prefix and len({c[1] for c in candidates}) > 1

    projected: list[Entry] = []
    for (source, category, label, value, aliases), group in zip(candidates, names, strict=True):
        tag = _LABELS[category]
        prefixed, suffixed = f"{tag}: {label}", f"{label} [{tag}]"
        if any(in_category[name, category] > 1 for name in group):
            display = f"{prefixed} [Built-in]" if use_prefix else f"{label} [{tag}, Built-in]"
        elif use_prefix:
            display = prefixed
        else:
            display = suffixed if any(counts[name] > 1 for name in group) else label
        raw = (label, display, prefixed, suffixed, *aliases)
        projected.append(Entry(source, category, label, display, value, frozenset(map(normalise, raw))))

    projected = _unique(projected, use_prefix)
    if use_prefix:
        return tuple(
            sorted(projected, key=lambda e: (_ORDER[e.category], e.base_label.casefold(), e.display_label.casefold()))
        )
    return tuple(
        sorted(projected, key=lambda e: (e.base_label.casefold(), _ORDER[e.category], e.display_label.casefold()))
    )


def _unique(projected: list[Entry], use_prefix: bool) -> list[Entry]:
    """Qualify display labels that still collide, adding the source identity after the first round."""
    round_ = 0
    while True:
        counts = Counter(normalise(entry.display_label) for entry in projected)
        if all(count == 1 for count in counts.values()):
            return projected
        identity = round_ > 0
        projected = [
            _relabel(entry, use_prefix, identity, round_) if counts[normalise(entry.display_label)] > 1 else entry
            for entry in projected
        ]
        round_ += 1


def _relabel(entry: Entry, use_prefix: bool, identity: bool, round_: int) -> Entry:
    tag = _LABELS[entry.category]
    source = f"Built-in, {entry.source}:{entry.value}" if identity else "Built-in"
    label = f"{tag}: {entry.base_label} [{source}]" if use_prefix else f"{entry.base_label} [{tag}, {source}]"
    label += f" [{round_}]" if round_ > 1 else ""
    return replace(entry, display_label=label, aliases=entry.aliases | {normalise(label)})


def resolve(options: Iterable[Entry], name: str) -> Entry | None:
    """A display label first, then any alias; an ambiguous name raises ValueError."""
    key = normalise(name)
    listed = tuple(options)
    for matches in (
        [entry for entry in listed if normalise(entry.display_label) == key],
        [entry for entry in listed if key in entry.aliases],
    ):
        if len(matches) > 1:
            raise ValueError(f"effect name {name!r} is ambiguous")
        if matches:
            return matches[0]
    return None
