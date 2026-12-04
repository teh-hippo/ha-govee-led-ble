"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import Model, ProtocolId, Read, apply_rules, uses_protocol_id
from ..protocol.advertisement import protocol_ids


class ProtocolConflictError(ValueError):
    """The lamp reports two protocol IDs at once: we cannot tell how it speaks, so it is not used."""


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.firmware: str | None = None
        self.hardware: str | None = None
        self.protocol_ids: frozenset[ProtocolId] = frozenset()  # what the latest advertisement carried
        self.advertised = False  # an advertisement has been seen, so `protocol_ids` is known

    def update(self, values: Mapping[str, str]) -> None:
        self.firmware = values.get("firmware", self.firmware)
        self.hardware = values.get("hardware", self.hardware)

    def advertisement(self, manufacturer_data: Mapping[int, bytes]) -> None:
        """Older lamps advertise no protocol ID; an advertisement without one says so."""
        self.protocol_ids, self.advertised = protocol_ids(manufacturer_data), True

    @property
    def protocol_id(self) -> ProtocolId | None:
        if len(self.protocol_ids) > 1:
            raise ProtocolConflictError(f"the lamp reports protocol IDs {_written(self.protocol_ids)} at once")
        return next(iter(self.protocol_ids), None)

    @property
    def missing(self) -> list[str]:
        """Identity values still unknown; the device is not ready until this is empty."""
        values = {Read.FIRMWARE: self.firmware, Read.HARDWARE: self.hardware}
        missing = [
            f"{read} version"
            for read, value in values.items()
            if read in self.model.status.reads and parse(value) is None
        ]
        if uses_protocol_id(self.model) and not self.advertised:
            missing.append("protocol ID (from its advertisement)")
        return missing

    @property
    def current(self) -> Model:
        """How to speak to the lamp now: the resolved model, or the declared one while identity is still being read."""
        try:
            return self.resolved
        except ValueError:
            return self.model

    @property
    def resolved(self) -> Model:
        """The model with its rules applied; ValueError while a value they need is unknown or conflicting."""
        return apply_rules(self.model, self.firmware, self.hardware, self.protocol_id, advertised=self.advertised)


def _written(ids: frozenset[ProtocolId]) -> str:
    return " and ".join(f"{protocol_type}/{code}" for protocol_type, code in sorted(ids))
