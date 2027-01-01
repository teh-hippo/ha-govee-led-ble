"""Per-field observed and requested values, and the last complete static appearance."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from itertools import count

from ..models.music import MusicInForce
from ..models.music_replies import InlineMusicObservation
from ..models.product import Resolved
from ..models.put_back import BRIGHTNESS_NUMBER
from ..models.section_colour import WhiteReport
from ..models.vocab import Capability, Read, Register
from ..protocol.converters import KelvinRange, PaletteTemperature, Rgb
from .status import (
    COLOUR_FALLBACK,
    MUSIC_IN_FORCE,
    SCENE_ASSIGNMENTS,
    FieldKey,
    is_static_mode,
)

_APPEARANCE_FIELDS = frozenset({"colour", "gradient", "level"})
_USE_OBSERVED = object()
# what the lamp is waited on for: True a button on its remote, False its word that it unpaired one, else None
REMOTE_WAITING = "remote_pairing_waiting"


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
    def __init__(self, model: Callable[[], Resolved], section_pages_report_static_appearance_in_any_mode: bool) -> None:
        self._model = model
        self.section_pages_report_static_appearance_in_any_mode = section_pages_report_static_appearance_in_any_mode
        self.fields: dict[FieldKey, Field] = {}
        self._generations = count(1)
        self.appearance_revision = 0
        self.remembered: dict[FieldKey, object] = {}  # what the lamp reported before Home Assistant restarted
        self._mode_model: Resolved | None = None
        self._section_kelvin: int | None = None
        self._inline_music: InlineMusicObservation | None = None
        self.accepted_music: MusicSelection | None = None
        self.music_in_force = MusicInForce()
        # Code and sensitivity on this link: the pick known to be playing, and one sent since with no word of it yet.
        self.own_music_pick: tuple[int, int] | None = None
        self.sent_music_pick: tuple[int, int] | None = None
        self.acknowledged_brightness: int | None = None
        self._baseline: dict[FieldKey, object] = {}
        # What an effect leaves alone, as it was while the lamp last showed a steady look.
        self._steady: dict[FieldKey, object] = {}

    @property
    def segments(self) -> int:
        return self._model().segments

    @property
    def kelvin(self) -> KelvinRange | None:
        return self._model().status.reported_whites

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
        if item.stale and isinstance(key, tuple) and key[0] == "part" and self._model().status.part_status.individual:
            # After a refusal, the last accepted switch may be newer than the last report.
            return self._baseline.get(key)
        return item.appearance

    def reported(self, key: FieldKey) -> object:
        """The value now, else what the lamp reported before Home Assistant restarted."""
        if key == MUSIC_IN_FORCE:
            return self.music_in_force
        if key in self._model().product.connection.fresh_only:
            item = self.field(key)
            return item.observed if not item.pending and item.confirmed and not item.stale else None
        value = self.value(key)
        return self.remembered.get(key) if value is None else value

    def music_sending(self, slug: str, sensitivity: int | None) -> None:
        """A reply about this pick confirms it, whether or not the lamp acknowledges it."""
        music = self._model().music
        assert music is not None
        mode = music.mode(slug)
        assert mode is not None
        self.sent_music_pick = mode.code, music.effective_sensitivity(sensitivity)

    def music_sent(
        self,
        slug: str,
        *,
        sensitivity: int | None,
        calm: bool | None,
        colour: Rgb | None,
        auto_colour: bool,
        target: str | None,
    ) -> None:
        music = self._model().music
        assert music is not None
        self.music_sending(slug, sensitivity)
        self.own_music_pick, self.sent_music_pick = self.sent_music_pick, None
        self.music_in_force = music.sent(
            self.music_in_force,
            slug,
            sensitivity=sensitivity,
            calm=calm,
            colour=colour,
            auto_colour=auto_colour,
            target=target,
        )

    def _music_observed(
        self, values: Mapping[FieldKey, object], detail: InlineMusicObservation | None, source: str | None
    ) -> InlineMusicObservation | None:
        """Keep what the reply says is in force, then fill it from the last full one."""
        music, mode = self._model().music, values.get("mode")
        if music is not None and detail is not None and isinstance(mode, tuple) and mode[0] == "music":
            played = mode[1], detail.sensitivity
            if played == self.sent_music_pick:
                self.own_music_pick, self.sent_music_pick = played, None
            if not (confirms := played == self.own_music_pick):
                self.own_music_pick = self.sent_music_pick = None
            taught = detail if confirms or detail.taught is None else detail.taught
            self.music_in_force = music.reported(self.music_in_force, mode[1], taught)
        elif mode is not None:
            self.own_music_pick = self.sent_music_pick = None
        if source != Read.BULK_STATUS or (previous := self.inline_music) is None or self.reported("mode") != mode:
            return detail
        if detail is None:
            return previous
        if not detail.complete:
            return replace(
                previous,
                sensitivity=detail.sensitivity,
                style=previous.style if detail.style is None else detail.style,
            )
        return detail

    def confirmed_colours(self) -> list[object] | None:
        """Only persist explicit intent that fresh source observations still support."""
        if not self._model().status.part_status.remembers_appearance:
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
        if not self._model().status.part_status.remembers_appearance:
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
            if not isinstance(value, tuple) and (
                type(value) is not int or not self.kelvin or self.kelvin.reported_rgb(value) is None
            ):
                continue
            if self.matches(key, value, item.observed):
                item.requested = self._baseline[key] = value

    def requires_fresh_position(self, key: object) -> bool:
        if key in self._model().product.connection.fresh_only:
            return True
        if key == Read.RELATIVE_BRIGHTNESS:
            return self._model().edge_evidence == key
        if (video := self._model().video) is None:
            return False
        if key == Read.WHITE_BALANCE:
            return video.white_balance is not None and video.white_balance.evidence == key
        return key == Read.WHOLE_RELATIVE_BRIGHTNESS or any(control.read == key for control in video.controls)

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
        for index, segments in enumerate(self._model().white_bars, 1):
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
        if (
            (policy := self._model().status.section_colour)
            and not policy.only_steady
            and any(isinstance(key, tuple) and key[0] == "colour" for key in generations)
        ):
            self.invalidate_mode()
        for item in self._current(generations):
            item.pending_match, item.stale = False, True

    def confirm(self, generations: Mapping[FieldKey, int], *, supersede_observation: bool = False) -> None:
        for item in self._current(generations):
            item.confirmed = True
            if supersede_observation:
                item.stale = True
        self._keep_steady()

    def guard(self, generations: Mapping[FieldKey, int]) -> None:
        for item in self._current(generations):
            item.confirmed, item.required = False, {}

    def require(self, generations: Mapping[FieldKey, int], values: Mapping[FieldKey, object]) -> None:
        for item in self._current(generations):
            item.required = dict(values)

    def complete(self, generations: Mapping[FieldKey, int], values: Mapping[FieldKey, object]) -> None:
        """Fill in what a request left to the lamp, once the lamp has been read."""
        for key in generations:
            if (item := self.field(key)).generation == generations[key]:
                item.requested = values[key]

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
        if isinstance(key, tuple) and key[0] == "colour" and (colour := self._model().static_colour):
            return colour.agrees(requested, observed, self.kelvin)
        return requested == observed

    @property
    def mode_read(self) -> bool:
        """Whether a mode reply has arrived on this link."""
        return self._mode_model is not None

    def invalidate_mode(self) -> None:
        self.own_music_pick = self.sent_music_pick = None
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
    def _shows_stored_look(self) -> bool:
        mode, look = self.field("mode"), self._model().appearance
        return self._mode_model is self._model() and not mode.stale and look is not None and mode.observed == look.mode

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
        if policy is None:
            return {}
        mode = values.get("mode")
        steady = is_static_mode(mode)
        reported = mode[1] if isinstance(mode, tuple) and steady else None
        combined = source == Read.BULK_STATUS
        colours = {key: value for key, value in values.items() if isinstance(key, tuple) and key[0] == "colour"}
        previous = self._section_kelvin
        if reported is not None or (policy.only_steady and mode is not None and not steady):
            self._section_kelvin = reported
        elif combined and (mode is not None or colours):
            self._section_kelvin = None
        kelvin = self._section_kelvin
        if kelvin is None or kelvin <= 0:
            if not steady:
                return {}
            # A page hidden by Kelvin is not fresh RGB, even across a reconnect.
            return {
                key: None
                for key, item in self.fields.items()
                if item.rendered is not _USE_OBSERVED and item.rendered is not None and key not in values
            }
        keys: tuple[tuple[str, int], ...] = ()
        if source in (Read.SEGMENTS, "colour_segments"):
            keys = tuple(colours)
        elif reported is not None:
            keys = tuple(("colour", n) for n in range(1, model.segments + 1))
        white = WhiteReport(
            kelvin, previous, steady, combined, model.segments, keys, colours, lambda key: self.field(key).appearance
        )
        return dict(policy.show(white))

    def _levels_shown(self, evidence: Mapping[FieldKey, object]) -> dict[FieldKey, object]:
        """What a section reported at level 0 shows as, where the lamp states it."""
        if (shown := self._model().status.level_zero_shows) is None:
            return {}
        return {
            key: shown for key, value in evidence.items() if isinstance(key, tuple) and key[0] == "level" and value == 0
        }

    def _sections_shown(self, evidence: Mapping[FieldKey, object]) -> dict[FieldKey, object]:
        """What every section shows once this reply joins the latest reports of the others."""
        shown_by = self._model().status.sections_shown
        reported = {key for key in evidence if isinstance(key, tuple) and key[0] == "colour"}
        if shown_by is None or not reported:
            return {}
        others = {
            key: item
            for key, item in self.fields.items()
            if isinstance(key, tuple) and key[0] == "colour" and key not in reported
        }
        latest = {**{key: item.observed for key, item in others.items()}, **{key: evidence[key] for key in reported}}
        settled = reported | {
            key for key, item in others.items() if not (item.stale or item.pending or item.pending_match is not None)
        }
        shown: dict[FieldKey, object] = {key: value for key, value in shown_by(latest).items() if key in settled}
        for key, item in others.items():
            if key in settled and key not in shown and item.rendered is not _USE_OBSERVED:
                shown[key] = item.observed
        return shown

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
        shown = self._sections_shown(evidence)
        shown_apart = shown.keys() - evidence.keys()  # display only: the reply says nothing new about these
        if rendered := {**self._display_overrides(evidence, source), **shown, **self._levels_shown(evidence)}:
            values = {**evidence, **rendered}
        changed = {key for key, value in values.items() if key in self.fields and self.fields[key].appearance != value}
        inline_music = self._music_observed(values, inline_music, source)
        if "mode" in evidence and self._observe_mode(evidence["mode"], inline_music):
            self.appearance_revision += 1
        self.revise_appearance(changed - {"mode"})
        if changed & {"music_retained", SCENE_ASSIGNMENTS}:
            self.appearance_revision += 1
        for key, value in values.items():
            item = self.field(key)
            item.rendered = rendered.get(key, _USE_OBSERVED)
            if (
                value is None
                and isinstance(key, tuple)
                and key[0] == "colour"
                and item.confirmed
                and key not in shown_apart
            ):
                item.requested = None
            if key not in evidence:
                continue
            item.observed, item.stale = evidence[key], False
            if key == "brightness":
                self.acknowledged_brightness = None
            mode_colour = model.white_bars and "mode" in evidence and isinstance(key, tuple) and key[0] == "colour"
            required = item.required
            complete = required is None or (
                bool(required) and all(k in evidence and self.matches(k, v, evidence[k]) for k, v in required.items())
            )
            if not item.confirmed:
                matches = not mode_colour and complete and self.matches(key, item.requested, evidence[key])
                if not item.pending:
                    item.confirmed = matches
                elif item.pending_match is not None:
                    item.pending_match = matches
        # Section pages report the static appearance in static mode, or in any mode where the lamp says so.
        segments = self.section_pages_report_static_appearance_in_any_mode or self._observed_static
        baseline = evidence if self.colour_fallback else values
        for key, value in baseline.items():
            if key in shown_apart:
                continue
            part = isinstance(key, tuple) and key[0] == "part"
            tracked = part or (segments and isinstance(key, tuple))
            if (
                segments
                and isinstance(key, tuple)
                and key[0] == "colour"
                and self._model().status.part_status.remembers_appearance
            ):
                item = self.field(key)
                if item.confirmed and not self.matches(key, item.requested, value):
                    item.requested = None
            if tracked and not self.matches(key, self._baseline.get(key), value):  # keep the Kelvin it rendered
                self._baseline[key] = value
        self._prune_segments()
        self._keep_steady()
        return changed

    def _keep_steady(self) -> None:
        """While the lamp shows a steady look, keep its overall brightness, smooth-change and part switches."""
        if not (self._observed_static or self._shows_stored_look):
            return
        parts = [key for key in self.fields if isinstance(key, tuple) and key[0] == "part"]
        kept: list[FieldKey] = ["brightness", BRIGHTNESS_NUMBER, Register.GRADUAL.value, *parts]
        for key in kept:
            if (value := self.value(key)) is not None:
                self._steady[key] = value

    def _steady_look(self) -> dict[FieldKey, object]:
        """The kept values a look carries, with overall brightness as the lamp counts it."""
        look = {key: value for key, value in self._steady.items() if key != "brightness"}
        model, shown = self._model(), self._steady.get("brightness")
        if type(shown) is not int:
            look.pop(BRIGHTNESS_NUMBER, None)
        elif type(number := look.get(BRIGHTNESS_NUMBER)) is not int or model.status.brightness_reply(number) != shown:
            look[BRIGHTNESS_NUMBER] = model.commands.brightness(shown)
        return look

    @property
    def steady_brightness(self) -> int | None:
        """Overall brightness while the lamp last showed a steady look, as the lamp counts it."""
        number = self._steady_look().get(BRIGHTNESS_NUMBER)
        return number if type(number) is int else None

    def forget_levels(self, kept: Iterable[FieldKey]) -> None:
        """Section levels a look did not send are unknown until the lamp reports them."""
        kept = set(kept)
        for store in (self._baseline, self.fields):
            for key in [key for key in store if isinstance(key, tuple) and key[0] == "level" and key not in kept]:
                del store[key]

    def white_bars(self) -> Iterable[tuple[tuple[int, ...], int]]:
        """Bars with a fresh temperature in the current static mode."""
        if not self._observed_static:
            return
        for index, segments in enumerate(self._model().white_bars, 1):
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
                        # A later mode change must not retire this edit with the previous white.
                        item.rendered = None
                self._baseline[key] = value

    def _shows_appearance(self, key: FieldKey) -> bool:
        return isinstance(key, tuple) and (
            key[0] in _APPEARANCE_FIELDS or key in self._model().status.part_status.put_back
        )

    def invalidate_appearance(self) -> None:
        self._section_kelvin = None
        for key in list(self._baseline):
            if self._shows_appearance(key):
                del self._baseline[key]
        for key, item in self.fields.items():
            if self._shows_appearance(key):
                if item.confirmed:
                    item.requested = None
                item.observed, item.rendered, item.stale = None, _USE_OBSERVED, True
        for key in list(self.remembered):
            if self._shows_appearance(key):
                del self.remembered[key]

    @property
    def baseline(self) -> dict[FieldKey, object] | None:
        """The steady look this identity can put back, or None while a colour of it is unknown.  Whatever else of it
        is unknown is absent."""
        self._prune_segments()
        capabilities = self._model().capabilities
        keys: list[FieldKey] = []
        if Capability.SEGMENT_RGB in capabilities:
            keys += [("colour", n) for n in range(1, self.segments + 1)]
        elif capabilities & {Capability.RGB, Capability.COLOUR_TEMP}:
            keys.append(("colour", 1))  # a whole-lamp colour reports as one section
        if any(self._baseline.get(key) is None for key in keys):
            return None
        further = (*(("level", n) for n in range(1, self.segments + 1)), *self._model().status.part_status.put_back)
        known: dict[FieldKey, object] = {
            key: value for key in further if (value := self._baseline.get(key)) is not None
        }
        appearance = {**{key: self._baseline[key] for key in keys}, **known, **self._steady_look()}
        sections = self._model().sections
        for n in range(1, self.segments + 1):
            gradient = self._baseline.get(("gradient", n))
            if (
                sections is not None
                and isinstance(gradient, tuple)
                and sections.shown(gradient[0]) == appearance.get(("colour", n))
            ):
                appearance["gradient", n] = gradient
        if self.kelvin and self.kelvin.palette_aliases:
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
