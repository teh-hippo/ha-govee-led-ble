"""One device: wires the link, identity, state, status decoding and commands together."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import cast

from homeassistant.core import HomeAssistant

from ..models.geometry import SceneGroupLayout
from ..models.product import Product, Resolved
from ..models.vocab import Read
from ..protocol.advertisement import read_advertisement
from ..protocol.transport import BulkAssembly
from . import status
from .commands import Commands, CompiledSubmission
from .encryption import EncryptionLatch
from .identity import Identity, IdentityUnresolvedError
from .intents import Intent, Snapshot
from .link import Link
from .state import DeviceState
from .status import REPORT, Ack, Reply
from .unexpected import UnexpectedMessages, kind


class Device:
    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        model: Product,
        *,
        latch: EncryptionLatch | None = None,
    ) -> None:
        self._bulk = BulkAssembly(asking=False)
        self.model = model
        self.identity = Identity(model)
        self.state = DeviceState(
            lambda: self.identity.current, model.connection.section_pages_report_static_appearance_in_any_mode
        )
        self.link = Link(
            hass,
            address,
            self._frame,
            self._lost,
            self._subscribed,
            addresses=model.connection.addresses,
            handshake_timeout=model.pacing.handshake,
            latch=EncryptionLatch() if latch is None else latch,
        )
        self.commands = Commands(model, self.link, self.identity, self.state, self._bulk)
        self.observation_revision = 0
        self._reply_generation = -1
        self._identity_replies: dict[str, str] = {}
        self._field_revisions: dict[str, int] = {}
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
        pair, encrypted = read_advertisement(manufacturer_data)
        self.identity.observe(pair, name)
        self.link.observe_advertisement(encrypted=encrypted)

    def allow(self, *changes: Intent) -> None:
        self.commands.allow(*changes)

    def check(self, intent: Intent) -> None:
        self.commands.check(intent)

    def static_snapshot(self) -> Snapshot | None:
        """Capture the complete static appearance for Effect Off."""
        m, state = self.identity.current, self.state
        appearance = state.baseline
        whites = {"colour", *(part.white_setting for part in m.parts)}
        if appearance is not None and any(
            isinstance(key, tuple)
            and key[0] in whites
            and isinstance(value, int)
            and m.commands.kelvin(value)[0] != value
            for key, value in appearance.items()
        ):
            # A reported temperature outside the writable range/grid cannot be put back exactly.
            appearance = None
        return None if appearance is None else Snapshot(appearance)

    async def refresh(self, *, give_way: bool = True) -> None:
        await self.commands.refresh(give_way=give_way)

    async def shutdown(self) -> None:
        self.commands.cancel()
        await self.commands.leave_remote_pairing()
        self.commands.reset()
        await self.link.shutdown()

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
        except IdentityUnresolvedError:
            # Without chosen rules only a version or protocol ID reply can be read.
            reply = status.decode_schema_reply(self.model.schema, frame)
            if reply is None:
                self.link.trace.record(self.link.generation, "notification_ignored", reason="identity_conflict")
            else:
                self._reply(reply, None)
            return
        event = status.decode(
            model,
            frame,
            self._bulk,
            factory_geometry=self.identity.factory_geometry,
            read_sections=self.commands.read_sections,
        )
        self._note_unexpected(model, frame, decoded=event is not None)
        if event is not None:
            self._reply(event, model)

    def _reply(self, event: Ack | Reply, model: Resolved | None) -> None:
        power_changed = False
        if isinstance(event, Reply):
            if self._reply_generation != self.link.generation:
                self._reply_generation = self.link.generation
                self._identity_replies.clear()
                self._field_revisions.clear()
            self._identity_replies.update(event.identity)
            self.identity.update(event.identity)
            if event.key == (Read.SCENE_GROUPS.value, 0):
                self.identity.scene_groups = cast(SceneGroupLayout, event.fields[Read.SCENE_GROUPS.value])
            if event.key[0] in (Read.SEGMENTS, "colour_segments") and model is not None and model.white_bars:
                event = replace(event, fields=self.state.overlay_bar_kelvin(event.fields))
            for key, value in event.display_only.items():
                self.state.field(key).rendered = value
            if event.key[0] == Read.LAMP_PRESETS:
                self.commands.observe(event)
                return
            if event.key[0] in (REPORT, Read.POWER) and "power" in event.fields:
                power = self.state.field("power")
                power_changed = power.observed is not None and power.observed != event.fields["power"]
            self.state.observe(event.fields, event.inline_music, source=event.key[0])
            for key in event.fields:
                self._field_revisions[str(key)] = self.observation_revision
        matched = self.commands.observe(event)
        if power_changed and not matched and self.state.field("power").pending_match is not True:
            self.commands.power_changed_outside()
        self.on_change()

    def _note_unexpected(self, model: Resolved, frame: bytes, *, decoded: bool) -> None:
        before = self.unexpected.reportable
        # A mode can be read by name while the rest of it is not.
        found = self.unexpected.note(model, frame, self._bulk.take(), decoded=decoded)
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
        if self.commands.end_remote_wait():  # a new connection finds the lamp no longer waiting
            self.on_change()

    def _lost(self) -> None:
        self.observation_revision += 1
        # Only waits for replies belong to the link; identity and state belong to the lamp and stay.
        self._bulk.reset()
        self.commands.reset()
        self.on_lost()
        self.on_change()
