"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import Model, Read, apply_rules
from ..protocol.advertisement import protocol_ids


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.firmware: str | None = None
        self.hardware: str | None = None
        self.protocol_ids: frozenset[tuple[int, int]] = frozenset()

    def update(self, values: Mapping[str, str]) -> None:
        self.firmware = values.get("firmware", self.firmware)
        self.hardware = values.get("hardware", self.hardware)

    def advertisement(self, manufacturer_data: Mapping[int, bytes]) -> None:
        if found := protocol_ids(manufacturer_data):
            self.protocol_ids = found

    @property
    def missing(self) -> list[Read]:
        """Identity reads still without a usable reply; the device is not ready until this is empty."""
        values = {Read.FIRMWARE: self.firmware, Read.HARDWARE: self.hardware}
        return [read for read, value in values.items() if read in self.model.status.reads and parse(value) is None]

    @property
    def resolved(self) -> Model:
        """The model with its rules applied; ValueError while a version they need is unknown."""
        return apply_rules(self.model, self.firmware, self.hardware)
