"""Model identity rules and their shared resolution helpers."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import KW_ONLY, dataclass, is_dataclass, replace
from enum import StrEnum
from itertools import product
from typing import TYPE_CHECKING, cast

from ..protocol.advertisement import ProtocolId
from .authoring import resolve_palette
from .geometry import Recipe
from .layered_presets import rgbic_layered_presets
from .music import RGBIC_SLUGS, Music, bulb_music, rgbic_music
from .normal_presets import normal_presets
from .versions import Version, parse

if TYPE_CHECKING:
    from .vocab import Capability, Control, EffectKind, Model, Outcome, Part


class IdentityValue(StrEnum):
    """What the lamp is: its reported versions, protocol ID and installed light count."""

    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    WIFI_FIRMWARE = "wifi_firmware"
    WIFI_HARDWARE = "wifi_hardware"
    PROTOCOL_ID = "protocol_id"
    PHYSICAL_IC_COUNT = "physical_ic_count"
    CONFIGURED_STRINGS = "configured_strings"

    @property
    def described(self) -> str:
        if self is IdentityValue.PROTOCOL_ID:
            return "protocol ID"
        if self is IdentityValue.PHYSICAL_IC_COUNT:
            return "installed light count"
        if self is IdentityValue.CONFIGURED_STRINGS:
            return "configured strings"
        return f"{self.value.replace('wifi_', 'Wi-Fi ').replace('_', ' ')} version"


_VERSIONS = (IdentityValue.FIRMWARE, IdentityValue.HARDWARE, IdentityValue.WIFI_FIRMWARE, IdentityValue.WIFI_HARDWARE)


@dataclass(frozen=True)
class Seen:
    """Inputs to rules after the model has selected the applicable versions and protocol ID."""

    firmware: Version | None
    hardware: Version | None
    protocol_id: ProtocolId | None
    protocol_known: bool
    wifi_firmware: Version | None = None
    wifi_hardware: Version | None = None
    protocol_advertised: bool = False


@dataclass(frozen=True)
class When:
    """One alternative of a case: every condition given must hold."""

    firmware_at_least: str | None = None
    hardware_at_least: str | None = None
    _: KW_ONLY
    hardware_below: str | None = None
    protocol_ids: frozenset[ProtocolId] | None = None
    advertised_only: bool = False
    firmware_one_of: frozenset[str] | None = None
    hardware_one_of: frozenset[str] | None = None
    wifi_firmware_below: str | None = None
    wifi_firmware_at_least: str | None = None
    wifi_hardware_at_least: str | None = None
    wifi_hardware_below: str | None = None
    wifi_hardware_one_of: frozenset[str] | None = None

    def _bounds(
        self, seen: Seen
    ) -> tuple[tuple[IdentityValue, Version | None, str | None, str | None, frozenset[str] | None], ...]:
        """Each version with its lower bound, upper bound and allowed values."""
        value = IdentityValue
        return (
            (value.FIRMWARE, seen.firmware, self.firmware_at_least, None, self.firmware_one_of),
            (value.HARDWARE, seen.hardware, self.hardware_at_least, self.hardware_below, self.hardware_one_of),
            (value.WIFI_FIRMWARE, seen.wifi_firmware, self.wifi_firmware_at_least, self.wifi_firmware_below, None),
            (
                value.WIFI_HARDWARE,
                seen.wifi_hardware,
                self.wifi_hardware_at_least,
                self.wifi_hardware_below,
                self.wifi_hardware_one_of,
            ),
        )

    def uses(self) -> frozenset[IdentityValue]:
        unseen = Seen(None, None, None, protocol_known=False)
        versions = {name for name, _value, *bounds in self._bounds(unseen) if bounds != [None, None, None]}
        return frozenset(versions | ({IdentityValue.PROTOCOL_ID} if self.protocol_ids is not None else set()))

    def __post_init__(self) -> None:
        if self.advertised_only and not self.protocol_ids:
            raise ValueError("an advertised controller rule needs protocol IDs")
        unseen = Seen(None, None, None, protocol_known=False)
        for _name, _value, least, below, one_of in self._bounds(unseen):
            for version in (*filter(None, (least, below)), *(one_of or ())):
                if parse(version) is None:
                    raise ValueError(f"a rule names version {version!r}, which does not parse")

    def holds(self, seen: Seen) -> bool:
        """Whether every condition holds. A value the lamp has not reported holds none."""
        if self.protocol_ids is not None and (not seen.protocol_known or seen.protocol_id not in self.protocol_ids):
            return False
        if self.advertised_only and not seen.protocol_advertised:
            return False
        for _name, value, least, below, one_of in self._bounds(seen):
            if least is None and below is None and one_of is None:
                continue
            if value is None:
                return False
            if least is not None and value < parse(least):  # type: ignore[operator]
                return False
            if below is not None and value >= parse(below):  # type: ignore[operator]
                return False
            if one_of is not None and value not in {parse(version) for version in one_of}:
                return False
        return True


@dataclass(frozen=True)
class Case:
    when: tuple[When, ...]
    then: Outcome


@dataclass(frozen=True)
class Rule:
    """The facets one reference check decides: the first case that holds applies, else `otherwise`."""

    mirrors: str
    cases: tuple[Case, ...]
    otherwise: Outcome

    def uses(self) -> frozenset[IdentityValue]:
        return frozenset().union(*(when.uses() for case in self.cases for when in case.when))

    def outcome(self, seen: Seen) -> Outcome:
        case = next((case for case in self.cases if any(when.holds(seen) for when in case.when)), None)
        return self.otherwise if case is None else case.then


def facet(owner: object, path: tuple[str, ...]) -> object:
    """Read a declared field, mapping entry or set member."""
    for name in path:
        if isinstance(owner, frozenset):
            return name in owner
        if isinstance(owner, Mapping):
            return owner.get(name)
        owner = getattr(owner, name)
    return owner


def _with[T](owner: T, path: tuple[str, ...], given: object) -> T:
    name, *rest = path
    if isinstance(owner, frozenset):
        return cast(T, owner | {name} if given else owner - {name})
    if isinstance(owner, Mapping):
        kept = {key: entry for key, entry in owner.items() if key != name}
        return cast(T, kept if given is None else kept | {name: given})
    if not is_dataclass(owner) or isinstance(owner, type):
        raise TypeError(f"cannot set {name} on {owner!r}")
    value = _with(getattr(owner, name), tuple(rest), given) if rest else given
    return replace(owner, **{name: value})


def _given(model: Model, outcomes: Iterable[Outcome]) -> Model:
    for outcome in outcomes:
        for path, value in outcome.facets().items():
            model = _with(model, path, value)
    return model


def required(model: Model) -> frozenset[IdentityValue]:
    """The identity values setup waits for and the protocol ID where a rule names it."""
    identity_reads = {value.value: value for value in IdentityValue}
    reads = {
        identity_reads[step.read.value]
        for step in model.identity.reads
        if not step.optional and step.reply_interval is None and step.read.value in identity_reads
    }
    reads.update(identity_reads[domain] for domain in model.status.bulk_connect if domain in identity_reads)
    needs_pair = model.identity.require_listed_protocol_id or IdentityValue.PROTOCOL_ID in _uses(model)
    if needs_pair:
        reads.add(IdentityValue.PROTOCOL_ID)
    return frozenset(reads)


def _uses(model: Model) -> frozenset[IdentityValue]:
    return frozenset().union(*(rule.uses() for rule in model.rules))


@dataclass(frozen=True)
class ModelAvailability:
    """The union for entity and options setup, deliberately without writers or command parameters."""

    capabilities: frozenset[Capability]
    effects: frozenset[EffectKind]
    scene_groups_enabled: bool
    calibrate_white_balance: bool
    refresh_installation: bool
    initialise_projector: bool
    controls: frozenset[Control]
    parts: tuple[Part, ...]


def any_identity(model: Model) -> ModelAvailability:
    found = outcomes(model)
    return ModelAvailability(
        capabilities=frozenset().union(*(m.capabilities for m in found)),
        effects=frozenset(kind for m in found for kind in m.effects),
        scene_groups_enabled=any(m.scene_groups_enabled for m in found),
        calibrate_white_balance=any(m.calibrate_white_balance for m in found),
        refresh_installation=any(m.refresh_installation for m in found),
        initialise_projector=any(m.projector_split is not None for m in found),
        controls=frozenset().union(*(m.controls for m in found)),
        parts=tuple({part.key: part for m in found for part in m.parts}.values()),
    )


def _music(music: Music, lights: int | None) -> Music:
    generated_slugs: frozenset[str] = frozenset()
    modes = music.modes
    if music.recipe is Recipe.RGBIC and lights is not None and lights >= 1:
        selectors = {mode.slug: mode.code for mode in music.modes if mode.slug in RGBIC_SLUGS}
        fixed = tuple(mode for mode in music.modes if mode.slug not in RGBIC_SLUGS)
        generated = rgbic_music(lights, music.rgbic).modes
        generated_slugs = frozenset(mode.slug for mode in generated)
        modes = (
            tuple(
                replace(mode, code=selectors[mode.slug])
                if mode.slug in selectors and selectors[mode.slug] != mode.code
                else mode
                for mode in generated
            )
            + fixed
        )
    elif music.recipe is Recipe.BULB and lights is not None and lights >= 1:
        modes = bulb_music(modes, lights)
    unknown = set(music.mode_overrides) - {mode.slug for mode in modes}
    if unknown:
        raise ValueError(f"unknown music mode override: {min(unknown)}")
    composed = []
    for selected in modes:
        mode = selected
        override = music.mode_overrides.get(mode.slug)
        if override is not None:
            if override.code is not None and override.code != mode.code:
                mode = replace(mode, code=override.code)
            if override.colour_modes is not None:
                if mode.slug not in generated_slugs:
                    raise ValueError(f"fixed music mode {mode.slug} permits code overrides only")
                if mode.preset is not None:
                    raise ValueError(f"music mode {mode.slug} has no inline colour")
                mode = replace(
                    mode, colour_modes=override.colour_modes, default_colour_mode=override.default_colour_mode
                )
        composed.append(mode)
    if len({mode.slug for mode in composed}) != len(composed) or len({mode.code for mode in composed}) != len(composed):
        raise ValueError("music mode slugs and codes must be unique")
    resolved = tuple(composed)
    return music if resolved == music.modes else replace(music, modes=resolved)


def build(model: Model) -> Model:
    """Compose music modes and build light-count-dependent presets from the declared recipes."""
    from .vocab import EffectKind  # noqa: PLC0415 - vocabulary imports the rule builder.

    lights = model.geometry.lights
    music = None if model.music is None else _music(model.music, lights)
    palette = None if model.palette is None else resolve_palette(model.palette)
    effects = model.effects
    if (
        palette is not None
        and palette.multi_families is not None
        and not any(family.supports_multi for family in palette.families)
        and EffectKind.PALETTE_COMBINED in effects
    ):
        effects = {kind: route for kind, route in effects.items() if kind is not EffectKind.PALETTE_COMBINED}
    layered = model.layered_presets
    if model.layered_recipe is Recipe.RGBIC and lights is not None and lights >= 1:
        layered = rgbic_layered_presets(lights)
    elif model.layered_recipe is Recipe.NORMAL and lights is not None and lights >= 1:
        layered = normal_presets(lights)
    elif model.layered_recipe is Recipe.GROUPED_METEORS and lights is not None:
        from .h66a0.presets import template_seeds  # noqa: PLC0415 - model declaration imports vocab.

        layered = template_seeds(lights)
    if (
        music is model.music
        and palette is model.palette
        and effects is model.effects
        and layered is model.layered_presets
    ):
        return model
    return replace(model, music=music, palette=palette, effects=effects, layered_presets=layered)


_RAW_OUTCOMES: dict[int, tuple[Model, tuple[Model, ...]]] = {}  # each model held, so its id stays its own
_OUTCOMES: dict[int, tuple[Model, tuple[Model, ...]]] = {}


def raw_outcomes(model: Model) -> tuple[Model, ...]:
    """Each rule combination applied to the model, before recipes are built."""
    if (cached := _RAW_OUTCOMES.get(id(model))) is None:
        chosen: dict[tuple[int, ...], list[Outcome]] = {}
        for seen in _samples(model):
            picked = [rule.outcome(seen) for rule in model.rules]
            chosen.setdefault(tuple(map(id, picked)), picked)
        cached = _RAW_OUTCOMES[id(model)] = (model, tuple(_given(model, picked) for picked in chosen.values()))
    return cached[1]


def outcomes(model: Model) -> tuple[Model, ...]:
    """The model as each identity a lamp can have resolves it, once each, for whatever must cover any identity."""
    if (cached := _OUTCOMES.get(id(model))) is None:
        cached = _OUTCOMES[id(model)] = (model, tuple(build(resolved) for resolved in raw_outcomes(model)))
    return cached[1]


def _samples(model: Model) -> Iterator[Seen]:
    """One identity for each way the rules tell lamps apart."""
    unseen = Seen(None, None, None, protocol_known=False)
    points: dict[IdentityValue, set[Version | None]] = {value: {(0, 0, 0)} for value in _VERSIONS}
    advertised: set[ProtocolId] = set()
    for when in (when for rule in model.rules for case in rule.cases for when in case.when):
        if when.advertised_only and when.protocol_ids:
            advertised.update(when.protocol_ids)
        for value, _seen, least, below, one_of in when._bounds(unseen):
            points[value] |= {parse(version) for version in filter(None, (least, below))}
            points[value] |= {
                (*version[:2], version[2] + bump) for version in map(parse, one_of or ()) if version for bump in (0, 1)
            }
    required_values = required(model)
    for value in set(_VERSIONS) - required_values:
        points[value].add(None)
    firmware, hardware, wifi_firmware, wifi_hardware = (points[value] for value in _VERSIONS)
    for found in product(firmware, hardware, (*model.identity.protocol_ids, None), wifi_firmware, wifi_hardware):
        seen = Seen(found[0], found[1], found[2], True, found[3], found[4])
        yield seen
        if seen.protocol_id in advertised:
            yield replace(seen, protocol_advertised=True)
