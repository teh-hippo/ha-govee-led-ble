"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import (
    IdentityValue,
    Model,
    ProtocolId,
    Read,
    Resolution,
    resolve,
    setup_needs,
)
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
        self._resolution: tuple[tuple[object, ...], Resolution] | None = None  # and what it was for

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

    def _known(self, value: IdentityValue) -> bool:
        if value is IdentityValue.PROTOCOL_ID:
            return self.advertised
        return parse(getattr(self, value)) is not None

    @property
    def known(self) -> frozenset[IdentityValue]:
        return frozenset(value for value in IdentityValue if self._known(value))

    @property
    def missing(self) -> list[str]:
        """The values setup waits for that are still unknown; the device is not ready until this is empty."""
        needs = setup_needs(self.model)
        return [
            f"{value.described} (from its advertisement)" if value is IdentityValue.PROTOCOL_ID else value.described
            for value in IdentityValue
            if value in needs and not self._known(value)
        ]

    @property
    def resolution(self) -> Resolution:
        """The rules as far as identity is known. ProtocolConflictError while the lamp reports two protocol IDs."""
        key = (self.firmware, self.hardware, self.wifi_firmware, self.wifi_hardware, self.protocol_ids, self.advertised)
        if self._resolution is None or self._resolution[0] != key:
            resolution = resolve(
                self.model,
                self.firmware,
                self.hardware,
                self.protocol_id,
                advertised=self.advertised,
                wifi_firmware=self.wifi_firmware,
                wifi_hardware=self.wifi_hardware,
            )
            self._resolution = (key, resolution)
        return self._resolution[1]

    @property
    def current(self) -> Model:
        """How to speak to the lamp now: every decided rule applied; an undecided one leaves its settings declared."""
        return self.resolution.known


def _written(ids: frozenset[ProtocolId]) -> str:
    return " and ".join(f"{protocol_type}/{code}" for protocol_type, code in sorted(ids))
