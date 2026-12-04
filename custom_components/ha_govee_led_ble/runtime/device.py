"""One device: wires the link, identity, state, status decoding and commands together."""

from collections.abc import Callable

from homeassistant.core import HomeAssistant

from ..models.vocab import Model, Read
from . import intents, status
from .commands import Commands
from .identity import Identity
from .intents import Intent, Query
from .link import Link
from .state import DeviceState
from .status import Reply


class Device:
    def __init__(self, hass: HomeAssistant, address: str, model: Model) -> None:
        self.hass, self.address, self.model = hass, address, model
        self.identity = Identity(model)
        self.state = DeviceState(model.commands.segments, model.commands.kelvin, model.status.retained_palette)
        # A held link is kept alive with the power query: its reply is ordinary state.
        keep_alive = (
            (model.pacing.keep_alive, intents.frames(model, Query(Read.POWER))[0])
            if Read.POWER in model.status.reads
            else None
        )
        self.link = Link(hass, address, self._frame, self._lost, model.pacing.idle_release, keep_alive)
        self.commands = Commands(model, self.link, self.identity, self.state)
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
        if (event := status.decode(self.model, frame)) is None:
            return
        if isinstance(event, Reply):
            self.identity.update(event.identity)
            self.state.observe(event.fields)
        self.commands.observe(event)
        self.on_change()

    def _lost(self) -> None:
        # Only waits for replies belong to the link; identity and state belong to the lamp and stay.
        self.commands.reset()
        self.on_lost()
        self.on_change()
