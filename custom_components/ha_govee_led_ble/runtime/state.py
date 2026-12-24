"""Per-field observed and requested values, and the last complete static appearance."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from itertools import count

from ..models.product import Resolved
from ..models.vocab import Capability, PartDialect, Read, SectionColour, WhiteBalanceScale
from ..protocol.converters import KelvinRange, PaletteTemperature, Rgb, temperature_tint
from .status import (
    COLOUR_FALLBACK,
    SCENE_ASSIGNMENTS,
    WHITE_WITHOUT_TEMPERATURE,
    FieldKey,
    InlineMusicObservation,
    is_static_mode,
)

_APPEARANCE_FIELDS = frozenset({"colour", "gradient", "level", "white_kelvin", "white_level", "ripple_speed"})
_PAIRED_RGB = KelvinRange(2000, 9000, palette_aliases=True)
_USE_OBSERVED = object()


@dataclass
class Field:
    observed: object = None  # only ever set from a device reply
    rendered: object = _USE_OBSERVED  # None hides a page whose current colour is unknown.
    requested: object = None
    confirmed: bool = True  # whether the requested value has its declared evidence
    generation: int = 0
    stale: bool = False  # the observed value predates the latest request
    required: Mapping[FieldKey, object] | None = None
    pending: set[int] = field(default_factory=set)
    pending_match: bool | None = None  # None until the write; then whether the latest eligible report matches

    @property
    def appearance(self) -> object:
        return self.observed if self.rendered is _USE_OBSERVED else self.rendered


@dataclass(frozen=True)
class MusicSelection:
    mode: tuple[str, int | None]
    sensitivity: int
    colour: Rgb | None

    def matches(self, mode: object, detail: InlineMusicObservation | None) -> bool:
        return (
            self.mode == mode
            and detail is not None
            and self.sensitivity == detail.sensitivity
            and self.colour == detail.colour
        )


class DeviceState:
    def __init__(self, model: Callable[[], Resolved], retained_palette: bool) -> None:
        self._model = model
        self.retained_palette = retained_palette
        self.fields: dict[FieldKey, Field] = {}
        self._generations = count(1)
        self.appearance_revision = 0
        self.remembered: dict[FieldKey, object] = {}  # what the lamp reported before Home Assistant restarted
        self._mode_model: Resolved | None = None
        self._section_kelvin: int | None = None
        self._inline_music: InlineMusicObservation | None = None
        self.accepted_music: MusicSelection | None = None
        self.acknowledged_brightness: int | None = None
        self._baseline: dict[FieldKey, object] = {}

    @property
    def segments(self) -> int:
        return self._model().segments

    @property
    def kelvin(self) -> KelvinRange:
        return self._model().status.reported_kelvin

    def field(self, key: FieldKey) -> Field:
        return self.fields.setdefault(key, Field())

    def value(self, key: FieldKey) -> object:
        """The requested value until confirmed and observed since; a confirmed Kelvin keeps its intent."""
        if (item := self.fields.get(key)) is None:
            return None
        if item.requested is not None and (
            not item.confirmed
            or item.appearance is None
            or item.stale
            or self.matches(key, item.requested, item.appearance)
        ):
            return item.requested
        if key == "mode" and self.accepted_music is not None:
            return self.accepted_music.mode
        if key == "brightness" and item.stale and self.acknowledged_brightness is not None:
            return self.acknowledged_brightness
        if (
            item.stale
            and isinstance(key, tuple)
            and key[0] == "part"
            and self._model().status.part_dialect is PartDialect.INDEXED
        ):
            # After a refusal, the last accepted switch may be newer than the last report.
            return self._baseline.get(key)
        return item.appearance

    def reported(self, key: FieldKey) -> object:
        """The value now, else what the lamp reported before Home Assistant restarted."""
        if key == Read.RELATIVE_BRIGHTNESS and self._model().supplementary_zones:
            return item.observed if (item := self.fields.get(key)) is not None and not item.stale else None
        if key == Read.GRADUAL and self.requires_fresh_position(key):
            item = self.field(key)
            return item.observed if not item.pending and item.confirmed and not item.stale else None
        value = self.value(key)
        return self.remembered.get(key) if value is None else value

    def confirmed_colours(self) -> list[object] | None:
        """Only persist explicit intent that fresh source observations still support."""
        if self._model().status.part_dialect not in {PartDialect.SOURCE, PartDialect.INDEXED_PALETTE}:
            return None
        colours = []
        for n in range(1, self.segments + 1):
            key = ("colour", n)
            item = self.field(key)
            value = item.requested
            if item.stale or not item.confirmed or not self.matches(key, value, item.observed):
                value = None
            colours.append(list(value) if isinstance(value, tuple) else value)
        return colours if any(value is not None for value in colours) else None

    def restore_colours(self, saved: object) -> None:
        if self._model().status.part_dialect not in {PartDialect.SOURCE, PartDialect.INDEXED_PALETTE}:
            return
        mode = self.value("mode")
        if not isinstance(saved, list) or len(saved) != self.segments or not is_static_mode(mode):
            return
        for n, stored in enumerate(saved, 1):
            key = ("colour", n)
            item = self.field(key)
            if item.stale or not item.confirmed or item.requested is not None:
                continue
            value = tuple(stored) if isinstance(stored, list) else stored
            if not isinstance(value, tuple) and (type(value) is not int or self.kelvin.reported_rgb(value) is None):
                continue
            if self.matches(key, value, item.observed):
                item.requested = self._baseline[key] = value

    def requires_fresh_position(self, key: object) -> bool:
        if key == Read.GRADUAL:
            return self._model().status.part_dialect is PartDialect.INDEXED_PALETTE
        if key == Read.RELATIVE_BRIGHTNESS:
            return self._model().edge_evidence == key
        return key in (Read.HDR_CONTRAST, Read.WHOLE_RELATIVE_BRIGHTNESS) or (
            key == Read.WHITE_BALANCE
            and (video := self._model().video) is not None
            and video.white_balance is WhiteBalanceScale.DIRECT_POSITION
        )

    def revise_appearance(self, keys: Iterable[FieldKey]) -> None:
        if any(key == "mode" or (isinstance(key, tuple) and key[0] == "colour") for key in keys):
            self.appearance_revision += 1

    def next_generation(self) -> int:
        """Reserve submission order before a deferred command knows its fields."""
        return next(self._generations)

    def request(
        self,
        values: Mapping[FieldKey, object],
        *,
        guarded: set[FieldKey] | None = None,
        generation: int | None = None,
    ) -> dict[FieldKey, int]:
        """Record requested values; the returned generations let a newer request supersede this one."""
        if generation is None:
            generation = self.next_generation()
        generations = dict.fromkeys(values, generation)
        for index, segments in enumerate(self._model().status.kelvin_bars, 1):
            if any(("colour", segment) in values for segment in segments):
                self.field(("bar_kelvin", index)).stale = True
        for key, value in values.items():
            item = self.field(key)
            if item.generation > generation:
                continue
            item.generation = generation
            item.pending_match = None
            item.requested, item.confirmed, item.stale = value, False, True
            strict_readback = self.requires_fresh_position(key)
            item.required = {} if strict_readback or (guarded and key in guarded) else None
            item.pending.add(item.generation)
        return generations

    def _current(self, generations: Mapping[FieldKey, int]) -> list[Field]:
        return [item for key, gen in generations.items() if (item := self.field(key)).generation == gen]

    def start_evidence(self, generations: Mapping[FieldKey, int]) -> None:
        """Observations before transmission cannot confirm or override this write."""
        if self._model().status.section_colour in (SectionColour.TINT, SectionColour.RETAIN) and any(
            isinstance(key, tuple) and key[0] == "colour" for key in generations
        ):
            self.invalidate_mode()
        for item in self._current(generations):
            item.pending_match, item.stale = False, True

    def confirm(self, generations: Mapping[FieldKey, int], *, supersede_observation: bool = False) -> None:
        for item in self._current(generations):
            item.confirmed = True
            if supersede_observation:
                item.stale = True

    def guard(self, generations: Mapping[FieldKey, int]) -> None:
        for item in self._current(generations):
            item.confirmed, item.required = False, {}

    def require(self, generations: Mapping[FieldKey, int], values: Mapping[FieldKey, object]) -> None:
        for item in self._current(generations):
            item.required = dict(values)

    def confirmed(self, generations: Mapping[FieldKey, int]) -> bool:
        """Whether every value of a request that no later one replaced has its evidence."""
        current = self._current(generations)
        return len(current) == len(generations) and all(item.confirmed for item in current)

    def finish(self, generations: Mapping[FieldKey, int]) -> None:
        for key, gen in generations.items():
            item = self.field(key)
            if gen in item.pending:
                if gen == item.generation:
                    if item.pending_match:
                        item.confirmed = True
                    item.pending_match = None
                if self.requires_fresh_position(key) and (gen != item.generation or not item.confirmed):
                    item.stale = True
                item.pending.remove(gen)

    def withdraw(self, generations: Mapping[FieldKey, int]) -> None:
        """Forget a request the device never received or refused."""
        for key, gen in generations.items():
            item = self.field(key)
            if item.generation == gen:
                item.requested, item.confirmed, item.required = None, True, None
                item.pending_match = None
            item.pending.discard(gen)

    def matches(self, key: FieldKey, requested: object, observed: object) -> bool:
        if key == "mode" and isinstance(requested, tuple) and requested[1] is None:  # any code of the mode asked for
            return isinstance(observed, tuple) and observed[0] == requested[0]
        colour = isinstance(key, tuple) and key[0] == "colour"
        if colour and isinstance(requested, int) and not isinstance(observed, int):
            m = self._model()
            if m.status.kelvin_bars or m.status.require_numeric_kelvin:
                return False
            if self.kelvin.palette_aliases and isinstance(observed, tuple):
                return self.kelvin.kelvin_of(observed) == requested
            return isinstance(observed, tuple) and self.kelvin.reported_rgb(requested) == observed
        if (
            colour
            and isinstance(requested, tuple)
            and isinstance(observed, int)
            and self._model().status.mode_pair_colour
        ):
            return _PAIRED_RGB.paired_kelvin(requested) == observed
        return requested == observed

    def invalidate_mode(self) -> None:
        self._mode_model = None
        self._section_kelvin = None

    @property
    def mode_current(self) -> bool:
        mode = self.field("mode")
        return mode.confirmed and not mode.stale and (mode.observed is None or self._mode_model is self._model())

    @property
    def colour_fallback(self) -> bool:
        mode = self.field("mode").observed
        return isinstance(mode, tuple) and mode[0] == COLOUR_FALLBACK

    @property
    def _observed_static(self) -> bool:
        mode = self.field("mode")
        return self._mode_model is self._model() and not mode.stale and is_static_mode(mode.observed)

    @property
    def inline_music(self) -> InlineMusicObservation | None:
        return self._inline_music if self.mode_current else None

    def _observe_mode(self, mode: object, detail: InlineMusicObservation | None) -> bool:
        """Update mode metadata and compare with the last accepted or observed appearance."""
        self._mode_model = self._model()
        previous, self._inline_music = self._inline_music, detail
        if self.accepted_music is not None:
            accepted, self.accepted_music = self.accepted_music, None
            return not accepted.matches(mode, detail)
        return previous != detail or ("mode" in self.fields and self.fields["mode"].observed != mode)

    def _display_overrides(self, values: Mapping[FieldKey, object], source: str | None) -> dict[FieldKey, object]:
        mode = values.get("mode")
        if isinstance(mode, tuple) and mode[0] == COLOUR_FALLBACK:
            display = ("static", mode[1])
            return {"mode": display, **self._section_overrides({**values, "mode": display}, source)}
        return self._section_overrides(values, source)

    def _section_overrides(self, values: Mapping[FieldKey, object], source: str | None) -> dict[FieldKey, object]:
        """Keep the current palette on the fields, separate from raw page evidence."""
        model = self._model()
        policy = model.status.section_colour
        if self._mode_model is not model:
            self._section_kelvin = None
        if policy is SectionColour.PAGE:
            return {}
        mode = values.get("mode")
        reported = mode[1] if isinstance(mode, tuple) and is_static_mode(mode) else None
        combined = source == Read.BULK_STATUS
        colours = [key for key in values if isinstance(key, tuple) and key[0] == "colour"]
        previous = self._section_kelvin
        if reported is not None or (policy is SectionColour.REFILL and mode is not None and not is_static_mode(mode)):
            self._section_kelvin = reported
        elif combined and (mode is not None or colours):
            self._section_kelvin = None
        kelvin = self._section_kelvin
        if kelvin is None or kelvin <= 0:
            if not is_static_mode(mode):
                return {}
            # A page hidden by Kelvin is not fresh RGB, even across a reconnect.
            return {
                key: None
                for key, item in self.fields.items()
                if item.rendered is not _USE_OBSERVED and item.rendered is not None and key not in values
            }
        if policy is SectionColour.REFILL:
            if not is_static_mode(mode):
                return {}
            tint = temperature_tint(kelvin)
            return {
                (key, n): value
                for n in range(1, model.segments + 1)
                for key, value in (("colour", tint), ("level", 100))
            }
        if source in (Read.SEGMENTS, "colour_segments"):
            keys = colours
        elif reported is not None:
            keys = [("colour", n) for n in range(1, model.segments + 1)]
        else:
            return {}
        if policy is SectionColour.RETAIN:
            if combined and colours:
                return {key: values[key] for key in colours}
            if kelvin == previous:
                return {key: self.field(key).appearance for key in keys}
            return dict.fromkeys(keys, kelvin)
        if combined:
            return {}
        return dict.fromkeys(keys, temperature_tint(kelvin))

    def observe(
        self,
        values: Mapping[FieldKey, object],
        inline_music: InlineMusicObservation | None = None,
        *,
        source: str | None = None,
    ) -> set[FieldKey]:
        """Confirm from the reply and record the resulting appearance for display and restoration."""
        if not values:
            return set()
        evidence = values
        model = self._model()
        if rendered := self._display_overrides(evidence, source):
            values = {**evidence, **rendered}
        changed = {key for key, value in values.items() if key in self.fields and self.fields[key].appearance != value}
        if (
            source == Read.BULK_STATUS
            and (previous_music := self.inline_music) is not None
            and self.reported("mode") == values.get("mode")
        ):
            if inline_music is None:
                inline_music = previous_music
            elif not inline_music.complete:
                inline_music = replace(
                    previous_music,
                    sensitivity=inline_music.sensitivity,
                    style=previous_music.style if inline_music.style is None else inline_music.style,
                )
        if "mode" in evidence and self._observe_mode(evidence["mode"], inline_music):
            self.appearance_revision += 1
        self.revise_appearance(changed - {"mode"})
        if changed & {"music_colour", "music_retained", SCENE_ASSIGNMENTS}:
            self.appearance_revision += 1
        for key, value in values.items():
            item = self.field(key)
            item.rendered = rendered.get(key, _USE_OBSERVED)
            if value is None and isinstance(key, tuple) and key[0] == "colour" and item.confirmed:
                item.requested = None
            if key not in evidence:
                continue
            item.observed, item.stale = evidence[key], False
            if key == "brightness":
                self.acknowledged_brightness = None
            mode_colour = (
                model.status.kelvin_bars and "mode" in evidence and isinstance(key, tuple) and key[0] == "colour"
            )
            required = item.required
            complete = required is None or (
                bool(required) and all(k in evidence and self.matches(k, v, evidence[k]) for k, v in required.items())
            )
            if not item.confirmed:
                matches = (
                    key != "video_inline"
                    and not mode_colour
                    and complete
                    and self.matches(key, item.requested, evidence[key])
                )
                if not item.pending:
                    item.confirmed = matches
                elif item.pending_match is not None:
                    item.pending_match = matches
        # Segment pages show the static appearance in static mode, or always where the palette is retained.
        segments = self.retained_palette or self._observed_static
        baseline = evidence if self.colour_fallback else values
        for key, value in baseline.items():
            part = isinstance(key, tuple) and key[0] == "part"
            tracked = part or (segments and isinstance(key, tuple))
            if (
                segments
                and isinstance(key, tuple)
                and key[0] == "colour"
                and self._model().status.part_dialect in {PartDialect.SOURCE, PartDialect.INDEXED_PALETTE}
            ):
                item = self.field(key)
                if item.confirmed and not self.matches(key, item.requested, value):
                    item.requested = None
            if tracked and not self.matches(key, self._baseline.get(key), value):  # keep the Kelvin it rendered
                self._baseline[key] = None if value is WHITE_WITHOUT_TEMPERATURE else value
        self._prune_segments()
        return changed

    def white_bars(self) -> Iterable[tuple[tuple[int, ...], int]]:
        """Bars with a fresh temperature in the current static mode."""
        if not self._observed_static:
            return
        for index, segments in enumerate(self._model().status.kelvin_bars, 1):
            item = self.field(("bar_kelvin", index))
            kelvin = item.observed
            if not item.stale and isinstance(kelvin, int) and kelvin > 0:
                yield segments, kelvin

    def overlay_bar_kelvin(self, values: Mapping[FieldKey, object]) -> dict[FieldKey, object]:
        """Combine fresh numeric per-bar temperatures with their section pages."""
        out = dict(values)
        for segments, kelvin in self.white_bars():
            for segment in segments:
                if ("colour", segment) in out:
                    out["colour", segment] = kelvin
        return out

    def _prune_segments(self) -> None:
        """Drop segment entries past the current segment count so shrunk strips never keep or restore stale segments."""
        if not any(
            isinstance(key, tuple) and key[0] in ("colour", "gradient", "level")
            for store in (self._baseline, self.fields)
            for key in store
        ):
            return
        try:
            limit = self.segments
        except ValueError:
            return
        for store in (self._baseline, self.fields):
            stale = [
                key
                for key in store
                if isinstance(key, tuple) and key[0] in ("colour", "gradient", "level") and key[1] > limit
            ]
            for key in stale:
                del store[key]

    def settle(self) -> None:
        """After a routine refresh, an unconfirmed request the device contradicts gives way to the device."""
        for item in self.fields.values():
            if not item.pending and not item.confirmed and item.observed is not None and not item.stale:
                item.requested, item.confirmed = None, True

    def delivered(self, values: Mapping[FieldKey, object]) -> None:
        """A delivered and acknowledged static write becomes the baseline, keeping Kelvin intent as Kelvin."""
        for key, value in values.items():
            if isinstance(key, tuple):
                if key[0] == "colour":
                    self._baseline.pop(("gradient", key[1]), None)  # one colour replaces all three
                    if (item := self.fields.get(key)) is not None and item.stale and item.rendered is not _USE_OBSERVED:
                        # A later mode change must not retire this edit with the old tint.
                        item.rendered = None
                self._baseline[key] = value

    def invalidate_appearance(self) -> None:
        self._section_kelvin = None
        for key in list(self._baseline):
            if isinstance(key, tuple) and key[0] in _APPEARANCE_FIELDS:
                del self._baseline[key]
        for key, item in self.fields.items():
            if isinstance(key, tuple) and key[0] in _APPEARANCE_FIELDS:
                if item.confirmed:
                    item.requested = None
                item.observed, item.rendered, item.stale = None, _USE_OBSERVED, True
        for key in list(self.remembered):
            if isinstance(key, tuple) and key[0] in _APPEARANCE_FIELDS:
                del self.remembered[key]

    @property
    def baseline(self) -> dict[FieldKey, object] | None:
        """The complete static appearance this identity can write back, or None while any part of it is unknown."""
        self._prune_segments()
        capabilities = self._model().capabilities
        keys: list[FieldKey] = []
        if Capability.SEGMENT_RGB in capabilities:
            keys += [("colour", n) for n in range(1, self.segments + 1)]
        elif capabilities & {Capability.RGB, Capability.COLOUR_TEMP}:
            keys.append(("colour", 1))  # a whole-lamp colour reports as one section
        if Capability.SEGMENT_BRIGHTNESS in capabilities:
            keys += [("level", n) for n in range(1, self.segments + 1)]
        if self._model().status.part_dialect is PartDialect.SOURCE:
            keys.extend((("white_kelvin", 3), ("white_level", 3), ("ripple_speed", 1)))
        if self._model().status.part_dialect in {PartDialect.SOURCE, PartDialect.INDEXED_PALETTE}:
            keys.extend(("part", part.enable) for part in self._model().parts)
        if any(self._baseline.get(key) is None for key in keys):
            return None
        for group in self._model().commands.brightness_groups:
            if any(self._baseline["level", n] != self._baseline["level", group[0]] for n in group[1:]):
                return None
        known_parts: dict[FieldKey, object] = {
            key: value for key, value in self._baseline.items() if isinstance(key, tuple) and key[0] == "part"
        }
        appearance = {**{key: self._baseline[key] for key in keys}, **known_parts}
        for n in range(1, self.segments + 1):
            gradient = self._baseline.get(("gradient", n))
            if isinstance(gradient, tuple) and gradient[0] == appearance.get(("colour", n)):
                appearance["gradient", n] = gradient
        if self.kelvin.palette_aliases:
            for n in range(1, self.segments + 1):
                key = ("colour", n)
                item = self.field(key)
                if (
                    isinstance(item.requested, tuple)
                    or not isinstance(item.observed, tuple)
                    or not self.matches(key, appearance[key], item.observed)
                ):
                    continue
                if (kelvin := self.kelvin.kelvin_of(item.observed)) is not None:
                    appearance[key] = (
                        PaletteTemperature(kelvin, item.observed)
                        if Capability.SEGMENT_COLOUR_TEMP in capabilities
                        else item.observed
                    )
        return appearance
