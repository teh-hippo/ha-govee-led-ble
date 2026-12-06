"""One device: wires the link, identity, state, status decoding and commands together."""

import logging
from collections.abc import Callable

from homeassistant.core import HomeAssistant

from ..models.vocab import Model
from ..protocol.transport import BulkAssembly
from . import status
from .commands import Commands
from .identity import Identity, ProtocolConflictError
from .intents import Intent
from .link import Link
from .state import DeviceState
from .status import REPORT, Reply

_LOGGER = logging.getLogger(__name__)


class Device:
    def __init__(self, hass: HomeAssistant, address: str, model: Model) -> None:
        self._bulk = BulkAssembly(asking=False)
        self.model = model
        self.identity = Identity(model)
        self.state = DeviceState(lambda: self.identity.current, model.status.retained_palette)
        self.link = Link(hass, address, self._frame, self._lost, model.pacing.idle_release, self._bulk.reset)
        self.commands = Commands(model, self.link, self.identity, self.state, self._bulk)
        self.on_change: Callable[[], None] = lambda: None  # observed state or identity changed
        self.on_lost: Callable[[], None] = lambda: None  # the lamp or the path to it ended the link

    async def submit(self, intent: Intent) -> int:
        return await self.commands.submit(intent)

    async def refresh(self) -> None:
        await self.commands.refresh()

    async def release(self) -> None:
        self.commands.cancel()
        await self.link.release()

    def _frame(self, frame: bytes) -> None:
        try:
            model = self.identity.current
        except ProtocolConflictError:
            return  # how the lamp speaks is unknown, so nothing it says is read
        if (event := status.decode(model, frame, self._bulk)) is None:
            _LOGGER.debug("%s: undecoded frame %s", self.link.address, frame.hex())
            return
        if isinstance(event, Reply):
            self.identity.update(event.identity)
            changed = self.state.observe(event.fields)
            if event.key[0] == REPORT:
                _LOGGER.debug("%s: reported %s unasked: %s", self.link.address, frame.hex(), event.fields)
            if event.key[0] == REPORT and "power" in changed:
                self.commands.power_changed_outside()
        self.commands.observe(event)
        self.on_change()

    def _lost(self) -> None:
        # Only waits for replies belong to the link; identity and state belong to the lamp and stay.
        self._bulk.reset()
        self.commands.reset()
        self.on_lost()
        self.on_change()
