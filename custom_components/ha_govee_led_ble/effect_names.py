"""Effect categories from options, and the effect names the light offers and accepts."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from .const import (
    CONF_EFFECT_CATEGORIES,
    EFFECT_CATEGORIES,
    EFFECT_OFF,
    FAMILY_CATEGORIES,
)
from .effects.content import (
    ACCUMULATION_KIND,
    DUAL_SECTION_KIND,
    LAYERED_KIND,
    MUSIC_KIND,
    NATIVE_DIY_KIND,
    NATIVE_PAINT_KIND,
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
    SCENE_GROUPS_KIND,
    SIZED_PALETTE_KIND,
    VIDEO_KIND,
)
from .models.product import Product, Resolved
from .models.vocab import Capability, EffectKind

_LABELS = {
    "scenes": "Scene",
    "video": "Video",
    "effects": "Effect",
    "multi_layered": "Multi-Layered",
    "reactive": "Reactive",
    "advanced": "Advanced",
}
# Uploaded effect kinds offered in the matching Studio category.
_EFFECT_CATEGORIES = {
    EffectKind.PAINTED: "effects",
    EffectKind.PALETTE: "effects",
    EffectKind.PALETTE_COMBINED: "multi_layered",
    EffectKind.LAYERED: "advanced",
    EffectKind.ACCUMULATION: "effects",
    EffectKind.SIZED_PALETTE: "effects",
    EffectKind.DUAL_SECTION: "effects",
    EffectKind.SPATIAL: "effects",
    EffectKind.PROJECTION: "effects",
    EffectKind.DRAWING: "effects",
    EffectKind.GROUPED: "multi_layered",
}
# Saved content kinds by category; kinds missing here (typed DIY) have no category and are never listed.
_KIND_CATEGORIES = {
    "scene_builtin": "scenes",
    "scene_palette": "scenes",
    "scene_layered": "scenes",
    VIDEO_KIND: "video",
    "static_rgb": "effects",
    PAINTED_KIND: "effects",
    PALETTE_KIND: "effects",
    PALETTE_COMBINED_KIND: "multi_layered",
    "grouped": "multi_layered",
    SCENE_GROUPS_KIND: "multi_layered",
    MUSIC_KIND: "reactive",
    LAYERED_KIND: "advanced",
    NATIVE_DIY_KIND: "advanced",
    NATIVE_PAINT_KIND: "advanced",
    ACCUMULATION_KIND: "effects",
    SIZED_PALETTE_KIND: "effects",
    DUAL_SECTION_KIND: "effects",
}
_ORDER = {category: index for index, category in enumerate(EFFECT_CATEGORIES)}
_SAVED_ID_CHARS = 8  # enough of a saved effect's id to tell two of the same name apart
_QUOTES = "\"'\u201c\u201d\u2018\u2019"


def supported_categories(model: Resolved) -> tuple[str, ...]:
    native = {"scenes"} if Capability.SCENE in model.capabilities else set()
    native |= {"reactive"} if Capability.MUSIC in model.capabilities else set()
    native |= {"video"} if Capability.VIDEO in model.capabilities else set()
    uploaded = {category for kind, category in _EFFECT_CATEGORIES.items() if kind in model.effects}
    if model.scene_groups_enabled:
        uploaded.add("multi_layered")
    if EffectKind.DRAWING in model.effects or EffectKind.PROJECTION in model.effects:
        uploaded.add("advanced")
    return tuple(category for category in EFFECT_CATEGORIES if category in native | uploaded)


def every_category(model: Product) -> tuple[str, ...]:
    """What some identity of the model takes: the choices offered before any lamp's identity is known."""
    available = {category for variant in model.variants for category in supported_categories(variant)}
    return tuple(category for category in EFFECT_CATEGORIES if category in available)


def categories_from_options(model: Resolved, options: Mapping[str, Any]) -> frozenset[str]:
    selected = options.get(CONF_EFFECT_CATEGORIES)
    if not isinstance(selected, list):
        return frozenset(supported_categories(model))
    return frozenset(str(value) for value in selected) & frozenset(supported_categories(model))


def native_categories(model: Resolved, options: Mapping[str, Any]) -> frozenset[str]:
    """List built-in names from selected categories or the model's default families."""
    categories = categories_from_options(model, options)
    families = model.default_effect_families
    if CONF_EFFECT_CATEGORIES in options or families is None:
        return categories
    kept = {FAMILY_CATEGORIES[family] for family in families}
    return frozenset(
        category for category in categories if category not in FAMILY_CATEGORIES.values() or category in kept
    )


def normalise(name: str) -> str:
    return " ".join(name.strip().strip(_QUOTES).strip().split()).casefold()


type Source = Literal["scene", "video", "music", "saved"]


@dataclass(frozen=True)
class Entry:
    source: Source
    category: str
    base_label: str
    display_label: str
    value: str  # catalogue key, music slug or saved item id
    aliases: frozenset[str]


def saved_effects(items: Sequence[Any], visible: frozenset[str] | None) -> tuple[tuple[str, str, str], ...]:
    """Compatible saved items as (category, name, id); `visible` None lists every category.

    Names shared by more than one item are left out: the name alone could not pick one.
    """
    counts = Counter(normalise(item.name) for item in items)
    return tuple(
        (category, item.name, item.id)
        for item in items
        if counts[normalise(item.name)] == 1
        and (category := _saved_category(item)) is not None
        and (visible is None or category in visible)
    )


def reserved_template_names(model: Resolved) -> frozenset[str]:
    """Names reserved by authoring templates and presets derived from this model."""
    labels = {"Paint"} if model.paint is not None else set()
    if model.palette is not None and {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED} & model.effects.keys():
        labels.update(
            family.label if style == family.substyles[0] else f"{family.label} / {style.label}"
            for family in model.palette.families
            for style in family.substyles
        )
    if model.music is not None:
        labels.update(mode.slug.replace("_", " ").title() for mode in model.music.modes)
    if model.video is not None:
        labels.update(mode.slug.title() for mode in model.video.modes)
    labels.update(preset.name for preset in model.layered_presets)
    labels.update(preset.name for preset in model.native_presets)
    return frozenset(map(normalise, labels))


def entries(
    model: Resolved, native: frozenset[str], *, prefix: bool, saved: Iterable[tuple[str, str, str]] = ()
) -> tuple[Entry, ...]:
    """Effect names: catalogue scenes supported by `model`'s scene axis, video modes, music modes, then saved
    effects."""
    candidates: list[tuple[Source, str, str, str, tuple[str, ...]]] = []
    if "scenes" in native and model.scenes is not None and Capability.SCENE in model.capabilities:
        candidates += [
            ("scene", "scenes", scene.label, key, (key,))
            for key, scene in model.scenes.by_name.items()
            if model.scenes.accepts(scene)
        ]
    if "video" in native and model.video is not None and Capability.VIDEO in model.capabilities:
        for video in model.video.modes:
            label = video.slug.replace("_", " ").title()
            candidates.append(("video", "video", label, video.slug, (f"Video: {label}",)))
    if "reactive" in native and model.music is not None and Capability.MUSIC in model.capabilities:
        for mode in model.music.modes:
            label = mode.slug.replace("_", " ").title()
            candidates.append(("music", "reactive", label, mode.slug, (f"Music: {label}",)))
    candidates += [("saved", category, name, item_id, ()) for category, name, item_id in saved]

    names = [frozenset(normalise(name) for name in (label, *aliases)) for _s, _c, label, _v, aliases in candidates]
    counts = Counter(name for group in names for name in group)
    counts[EFFECT_OFF] += 1
    in_category = Counter((name, c[1]) for c, group in zip(candidates, names, strict=True) for name in group)
    use_prefix = prefix and len({c[1] for c in candidates}) > 1

    projected: list[Entry] = []
    for (source, category, label, value, aliases), group in zip(candidates, names, strict=True):
        tag, kind = _LABELS[category], "Saved" if source == "saved" else "Built-in"
        prefixed, suffixed = f"{tag}: {label}", f"{label} [{tag}]"
        if any(in_category[name, category] > 1 for name in group):
            display = f"{prefixed} [{kind}]" if use_prefix else f"{label} [{tag}, {kind}]"
        elif use_prefix:
            display = prefixed
        else:
            display = suffixed if any(counts[name] > 1 for name in group) else label
        bare = () if source == "saved" and normalise(label) == EFFECT_OFF else (label,)
        raw = (*bare, display, prefixed, suffixed, *aliases)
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
    deferred: list[Entry] = []
    while True:
        counts = Counter(normalise(entry.display_label) for entry in projected)
        if all(count == 1 for count in counts.values()):
            break
        next_round = []
        seen: set[tuple[str, str]] = set()
        stuck: set[tuple[str, str]] = set()
        transitions: list[tuple[str, str] | None] = []
        for entry in projected:
            current = normalise(entry.display_label)
            transition = None
            updated = entry
            if counts[current] > 1:
                updated = _relabel(entry, use_prefix, round_)
                transition = (current, normalise(updated.display_label))
                if round_ > 1 and transition in seen:
                    stuck.add(transition)
                seen.add(transition)
            next_round.append(updated)
            transitions.append(transition)
        deferred.extend(entry for entry, key in zip(projected, transitions, strict=True) if key in stuck)
        projected = [entry for entry, key in zip(next_round, transitions, strict=True) if key not in stuck]
        round_ += 1
    occupied = {normalise(entry.display_label) for entry in projected}
    collisions = sorted(deferred, key=lambda e: (e.category, e.source, e.value, e.base_label))
    allocated = projected
    for entry in collisions:
        for suffix in range(2, len(occupied) + 3):
            label = f"{entry.display_label} [{suffix}]"
            key = normalise(label)
            if key not in occupied:
                occupied.add(key)
                allocated.append(replace(entry, display_label=label, aliases=entry.aliases | {key}))
                break
    return allocated


def _relabel(entry: Entry, use_prefix: bool, round_: int) -> Entry:
    tag = _LABELS[entry.category]
    kind = "Saved" if entry.source == "saved" else "Built-in"
    identity_label = entry.value[:_SAVED_ID_CHARS] if entry.source == "saved" else f"{entry.source}:{entry.value}"
    source = f"{kind}, {identity_label}" if round_ else kind
    label = f"{tag}: {entry.base_label} [{source}]" if use_prefix else f"{entry.base_label} [{tag}, {source}]"
    if round_ > 1:
        label += f" [{round_}]"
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


def _saved_category(item: Any) -> str | None:
    return _KIND_CATEGORIES.get(item.kind)
