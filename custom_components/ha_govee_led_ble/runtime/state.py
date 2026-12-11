"""Per-field observed and requested values, and the last complete static appearance."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..models.vocab import Capability, Model
from ..protocol.converters import KelvinRange
from .status import FieldKey


@dataclass
class Field:
    observed: object = None  # only ever set from a device reply
    requested: object = None
    confirmed: bool = True  # whether the requested value has its declared evidence
    generation: int = 0
    stale: bool = False  # the observed value predates the latest request


class DeviceState:
    def __init__(self, model: Callable[[], Model], retained_palette: bool) -> None:
        self._model = model  # the lamp as its identity gives it now
        self.retained_palette = retained_palette
        self.fields: dict[FieldKey, Field] = {}
        self.remembered: dict[FieldKey, object] = {}  # what the lamp reported before Home Assistant restarted
        self.scene: str | None = None  # the scene last asked for, which a selector several scenes share cannot name
        self._baseline: dict[FieldKey, object] = {}

    @property
    def segments(self) -> int:
        return self._model().commands.segments

    @property
    def kelvin(self) -> KelvinRange:
        return self._model().commands.kelvin

    def field(self, key: FieldKey) -> Field:
        return self.fields.setdefault(key, Field())

    def value(self, key: FieldKey) -> object:
        """The requested value until confirmed and observed since; a confirmed Kelvin keeps its intent."""
        if (item := self.fields.get(key)) is None:
            return None
        if item.requested is not None and (
            not item.confirmed
            or item.observed is None
            or item.stale
            or self.matches(key, item.requested, item.observed)
        ):
            return item.requested
        return item.observed

    def reported(self, key: FieldKey) -> object:
        """The value now, else what the lamp reported before Home Assistant restarted."""
        value = self.value(key)
        return self.remembered.get(key) if value is None else value

    def request(self, values: Mapping[FieldKey, object]) -> dict[FieldKey, int]:
        """Record requested values; the returned generations let a newer request supersede this one."""
        generations = {}
        for key, value in values.items():
            item = self.field(key)
            item.generation += 1
            item.requested, item.confirmed, item.stale = value, False, True
            generations[key] = item.generation
        return generations

    def _current(self, generations: Mapping[FieldKey, int]) -> list[Field]:
        return [item for key, gen in generations.items() if (item := self.field(key)).generation == gen]

    def confirm(self, generations: Mapping[FieldKey, int]) -> None:
        for item in self._current(generations):
            item.confirmed = True

    def confirmed(self, generations: Mapping[FieldKey, int]) -> bool:
        """Whether every value of a request that no later one replaced has its evidence."""
        current = self._current(generations)
        return len(current) == len(generations) and all(item.confirmed for item in current)

    def withdraw(self, generations: Mapping[FieldKey, int]) -> None:
        """Forget a request the device never received or refused."""
        for item in self._current(generations):
            item.requested, item.confirmed = None, True

    def matches(self, key: FieldKey, requested: object, observed: object) -> bool:
        if key == "mode" and isinstance(requested, tuple) and requested[1] is None:  # any code of the mode asked for
            return isinstance(observed, tuple) and observed[0] == requested[0]
        colour = isinstance(key, tuple) and key[0] == "colour"
        if colour and isinstance(requested, int) and not isinstance(observed, int):
            return self.kelvin(requested)[1] == observed  # a Kelvin request renders as its companion colour
        return requested == observed

    def observe(self, values: Mapping[FieldKey, object]) -> set[FieldKey]:
        """Record what the device reports; returns the keys whose observed value changed."""
        changed = {key for key, value in values.items() if key in self.fields and self.fields[key].observed != value}
        for key, value in values.items():
            item = self.field(key)
            item.observed, item.stale = value, False
            if not item.confirmed and self.matches(key, item.requested, value):
                item.confirmed = True  # any later reply carrying the requested value is its evidence
        # Segment pages show the static appearance in static mode, or always where the palette is retained.
        mode = self.field("mode").observed
        segments = self.retained_palette or (isinstance(mode, tuple) and mode[0] == "static")
        for key, value in values.items():
            part = isinstance(key, tuple) and key[0] == "part"  # part flags hold whatever the mode
            tracked = part or (segments and isinstance(key, tuple))
            if tracked and not self.matches(key, self._baseline.get(key), value):  # keep the Kelvin it rendered
                self._baseline[key] = value
        self._prune_segments()
        return changed

    def _prune_segments(self) -> None:
        """Drop segment entries past the current segment count so shrunk strips never keep or restore stale segments."""
        if not any(
            isinstance(key, tuple) and key[0] in ("colour", "level")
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
                key for key in store if isinstance(key, tuple) and key[0] in ("colour", "level") and key[1] > limit
            ]
            for key in stale:
                del store[key]

    def settle(self) -> None:
        """After a routine refresh, an unconfirmed request the device contradicts gives way to the device."""
        for item in self.fields.values():
            if not item.confirmed and item.observed is not None and not item.stale:
                item.requested, item.confirmed = None, True

    def delivered(self, values: Mapping[FieldKey, object]) -> None:
        """A delivered and acknowledged static write becomes the baseline, keeping Kelvin intent as Kelvin."""
        self._baseline.update((key, value) for key, value in values.items() if isinstance(key, tuple))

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
        if any(key not in self._baseline for key in keys):
            return None
        known_parts: dict[FieldKey, object] = {
            key: value for key, value in self._baseline.items() if isinstance(key, tuple) and key[0] == "part"
        }
        return {**{key: self._baseline[key] for key in keys}, **known_parts}  # never a part flag it has not seen
