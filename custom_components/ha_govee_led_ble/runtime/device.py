"""One device: wires the link, identity, state, status decoding and commands together."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import cast

from homeassistant.core import HomeAssistant

from ..models.geometry import SceneGroupLayout
from ..models.vocab import Model, Read
from ..protocol.advertisement import read_advertisement
from ..protocol.transport import BulkAssembly
from . import intents, status
from .commands import Commands, CompiledSubmission
from .encryption import EncryptionLatch
from .identity import Identity, ProtocolConflictError
from .intents import Intent, Snapshot
from .link import Link
from .state import DeviceState
from .status import REPORT, Reply
from .unexpected import MODE_REPLY, UnexpectedMessages, explain, kind


class Device:
    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        model: Model,
        *,
        latch: EncryptionLatch | None = None,
    ) -> None:
        self._bulk = BulkAssembly(asking=False)
        self.model = model
        self.identity = Identity(model)
        self.state = DeviceState(lambda: self.identity.current, model.status.retained_palette)
        self.link = Link(
            hass,
            address,
            self._frame,
            self._lost,
            model.pacing.idle_release,
            self._subscribed,
            handshake_timeout=model.pacing.handshake,
            latch=EncryptionLatch() if latch is None else latch,
        )
        self.commands = Commands(model, self.link, self.identity, self.state, self._bulk)
        self.observation_revision = 0
        self._reply_generation = -1
        self._identity_replies: dict[str, str] = {}
        self._field_revisions: dict[str, int] = {}
        self.advertised_protocols: list[tuple[int, int]] = []
        self.on_change: Callable[[], None] = lambda: None  # observed state or identity changed
        self.on_lost: Callable[[], None] = lambda: None
        self.unexpected = UnexpectedMessages()
        self.on_unexpected: Callable[[], None] = lambda: None  # what is worth reporting changed

    async def submit(
        self,
        intent: Intent,
        owner: object = None,
        *,
        when: Callable[[], bool] | None = None,
        still_current: Callable[[], bool] | None = None,
        selector_when: Callable[[], bool] | None = None,
        submission: CompiledSubmission | None = None,
    ) -> bool:
        return await self.commands.submit(
            intent, owner, when=when, still_current=still_current, selector_when=selector_when, submission=submission
        )

    def advertisement(self, manufacturer_data: Mapping[int, bytes], name: str = "") -> None:
        found, encrypted = read_advertisement(manufacturer_data)
        if found:
            self.advertised_protocols = sorted(found)
        self.identity.observe_advertisement(found, name)
        self.link.observe_advertisement(encrypted=encrypted)

    def check(self, intent: Intent) -> None:
        self.commands.check(intent)

    def snapshot(self, *, static: bool = False, verified_custom: Intent | None = None) -> Snapshot | None:
        """Capture the current, replayable appearance. `static` explicitly requests the retained static palette."""
        m, state = self.identity.current, self.state
        appearance = state.baseline
        if appearance is not None and any(
            isinstance(key, tuple)
            and key[0] in ("colour", "white_kelvin")
            and isinstance(value, int)
            and m.commands.kelvin(value)[0] != value
            for key, value in appearance.items()
        ):
            # A reported temperature outside the writable range/grid cannot be put back exactly.
            appearance = None
        if static:
            return None if appearance is None else Snapshot(appearance)
        if not state.mode_current:
            return None
        mode = state.field("mode").observed
        if m.video is not None and m.video.fresh_mode and isinstance(mode, tuple) and mode[0] == "video":
            return None

        def reported(key: status.FieldKey) -> object:
            if state.requires_fresh_position(key):
                item = state.field(key)
                return item.observed if not item.pending and item.confirmed and not item.stale else None
            return state.reported(key)

        effect: (
            intents.Scene | intents.SceneGroups | intents.MusicIntent | intents.VideoIntent | intents.Uploaded | None
        )
        effect = self.commands.recover_effect(verified_custom)
        if effect is None:
            if self.commands.has_authored_selector(mode):
                return None
            effect = intents.resumed(m, mode, reported)
            if isinstance(effect, intents.Scene) and m.scenes is not None:
                scene = m.scenes.by_name[effect.key]
                if scene.speed_range is not None or scene.speed_options > 1:
                    return None
            if isinstance(effect, intents.MusicIntent):
                observed = state.inline_music
                effect = (
                    None
                    if observed is None
                    else replace(
                        effect,
                        sensitivity=observed.sensitivity,
                        colour=observed.colour,
                        auto_colour=observed.colour is None,
                        whole_colour=observed.colour is not None,
                    )
                )
        static_mode = isinstance(mode, tuple) and mode[0] == "static"
        if effect is None and not (static_mode and m.restorable and appearance is not None):
            return None
        return Snapshot(appearance if static_mode else None, effect, intents.settings(m, reported))

    async def refresh(self) -> None:
        await self.commands.refresh()

    async def release(self) -> None:
        self.commands.cancel()
        await self.link.release()

    def connection_evidence(self) -> dict[str, object] | None:
        if not self.link.connected or self._reply_generation != self.link.generation:
            return None
        return {
            "generation": self.link.generation,
            "write_characteristic": self.link.write_evidence(),
            "identity_replies": dict(self._identity_replies),
            "field_revisions": dict(self._field_revisions),
        }

    def _frame(self, frame: bytes) -> None:
        self.observation_revision += 1
        try:
            model = self.identity.current
            event = status.decode(model, frame, self._bulk, factory_geometry=self.identity.factory_geometry)
        except ProtocolConflictError:
            self.link.trace.record(self.link.generation, "notification_ignored", reason="identity_conflict")
            return  # No schema is available to decode this notification.
        self._note_unexpected(model, frame, decoded=event is not None)
        if event is None:
            return
        if isinstance(event, Reply):
            if self._reply_generation != self.link.generation:
                self._reply_generation = self.link.generation
                self._identity_replies.clear()
                self._field_revisions.clear()
            self._identity_replies.update(event.identity)
            self.identity.update(event.identity)
            if event.key == (Read.SCENE_GROUPS.value, 0):
                self.identity.scene_groups = cast(SceneGroupLayout, event.fields[Read.SCENE_GROUPS.value])
            if event.key[0] in ("segments", "colour_segments") and model.status.kelvin_bars:
                event = replace(event, fields=self.state.overlay_bar_kelvin(event.fields))
            changed = self.state.observe(event.fields, event.inline_music)
            for key in event.fields:
                self._field_revisions[str(key)] = self.observation_revision
            if event.key[0] == REPORT and "power" in changed:
                self.commands.power_changed_outside()
        self.commands.observe(event)
        self.on_change()

    def _note_unexpected(self, model: Model, frame: bytes, *, decoded: bool) -> None:
        before = self.unexpected.reportable
        # A mode can be read by name while the rest of it is not.
        found = explain(model, frame) if not decoded or frame.startswith(MODE_REPLY) else None
        if found is not None:
            self.unexpected.add(found, self.link.generation)
        elif decoded:
            self.unexpected.clear(frame)
        if found is not None or not decoded:
            self.link.trace.record(
                self.link.generation,
                "notification_undecoded",
                message=kind(frame) if found is None else found.message,
                reason="unused" if found is None else found.reason,
            )
        if self.unexpected.reportable != before:
            self.on_unexpected()

    def _subscribed(self) -> None:
        self._bulk.reset()
        self.state.invalidate_mode()

    def _lost(self) -> None:
        self.observation_revision += 1
        # Only waits for replies belong to the link; identity and state belong to the lamp and stay.
        self._bulk.reset()
        self.commands.reset()
        self.on_lost()
        self.on_change()
