"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import IDENTITY_READS, IdentityUnknownError, Model, ProtocolId, Read, apply_rules, uses_protocol_id
from ..protocol.advertisement import protocol_ids


class ProtocolConflictError(ValueError):
    """The lamp reports two protocol IDs at once: we cannot tell how it speaks, so it is not used."""


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.firmware: str | None = None
        self.hardware: str | None = None
        self.wifi_firmware: str | None = None
        self.wifi_hardware: str | None = None
        self.protocol_ids: frozenset[ProtocolId] = frozenset()
        self.advertised = False  # an advertisement has been seen, so `protocol_ids` is known
        self._resolved: tuple[tuple[object, ...], Model] | None = None  # the rules' outcome and what it was for

    def update(self, values: Mapping[str, str]) -> None:
        self.firmware = values.get(Read.FIRMWARE, self.firmware)
        self.hardware = values.get(Read.HARDWARE, self.hardware)
        self.wifi_firmware = values.get(Read.WIFI_FIRMWARE, self.wifi_firmware)
        self.wifi_hardware = values.get(Read.WIFI_HARDWARE, self.wifi_hardware)

    def advertisement(self, manufacturer_data: Mapping[int, bytes]) -> None:
        """Older lamps advertise no protocol ID. One already seen is never forgotten: an advertisement can arrive
        before HA merges the data that carries it, and a later one corrects the identity with a reload."""
        if found := protocol_ids(manufacturer_data):
            self.protocol_ids = found
        self.advertised = True

    @property
    def protocol_id(self) -> ProtocolId | None:
        if len(self.protocol_ids) > 1:
            raise ProtocolConflictError(f"the lamp reports protocol IDs {_written(self.protocol_ids)} at once")
        return next(iter(self.protocol_ids), None)

    @property
    def missing(self) -> list[str]:
        """Identity values still unknown; the device is not ready until this is empty."""
        missing = [
            f"{read.replace('_', ' ')} version"
            for read in IDENTITY_READS
            if read in self.model.status.reads and parse(getattr(self, read)) is None
        ]
        if uses_protocol_id(self.model) and not self.advertised:
            missing.append("protocol ID (from its advertisement)")
        return missing

    @property
    def current(self) -> Model:
        """How to speak to the lamp now: the resolved model, or the declared one while identity is still being read."""
        try:
            return self.resolved
        except IdentityUnknownError:
            return self.model

    @property
    def resolved(self) -> Model:
        """The model with its rules applied. IdentityUnknownError while a value they need is unknown;
        ProtocolConflictError while the lamp reports two protocol IDs."""
        key = (self.firmware, self.hardware, self.wifi_firmware, self.wifi_hardware, self.protocol_ids, self.advertised)
        if self._resolved is None or self._resolved[0] != key:
            model = apply_rules(
                self.model,
                self.firmware,
                self.hardware,
                self.protocol_id,
                advertised=self.advertised,
                wifi_firmware=self.wifi_firmware,
                wifi_hardware=self.wifi_hardware,
            )
            self._resolved = (key, model)
        return self._resolved[1]


def _written(ids: frozenset[ProtocolId]) -> str:
    return " and ".join(f"{protocol_type}/{code}" for protocol_type, code in sorted(ids))
