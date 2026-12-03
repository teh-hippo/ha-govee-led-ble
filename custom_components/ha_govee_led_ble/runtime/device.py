"""One device: wires the link, identity, state, status decoding and commands together."""

from collections.abc import Callable

from homeassistant.core import HomeAssistant

from ..models.vocab import Model
from . import status
from .commands import Commands
from .identity import Identity
from .intents import Intent
from .link import Link
from .state import DeviceState
from .status import Reply


class Device:
    def __init__(self, hass: HomeAssistant, address: str, model: Model) -> None:
        self.hass, self.address, self.model = hass, address, model
        self.identity = Identity(model)
        self.state = DeviceState(model.commands.segments, model.commands.kelvin, model.status.retained_palette)
        self.link = Link(hass, address, self._frame, self._closed, model.pacing.idle_release)
        self.commands = Commands(model, self.link, self.identity, self.state)
        self.on_change: Callable[[], None] = lambda: None  # observed state or identity changed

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

    def _closed(self, planned: bool) -> None:
        # Pending waits belong to the subscription; identity and the baseline survive only a planned release.
        self.commands.reset()
        if not planned:
            self.identity.reset()
            self.state.lose()
        self.on_change()
