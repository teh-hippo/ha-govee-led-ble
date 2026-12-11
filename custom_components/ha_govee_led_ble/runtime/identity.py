"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import IdentityValue, Model, ProtocolId, Read, required, resolve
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
        self.physical_ic_count: int | None = None  # the lights it counts installed
        self.protocol_ids: frozenset[ProtocolId] = frozenset()
        self.advertised = False  # an advertisement has been seen, so `protocol_ids` is known
        self._resolved: tuple[tuple[object, ...], Model] | None = None  # and what it was for

    def update(self, values: Mapping[str, str]) -> None:
        self.firmware = values.get(Read.FIRMWARE, self.firmware)
        self.hardware = values.get(Read.HARDWARE, self.hardware)
        self.wifi_firmware = values.get(Read.WIFI_FIRMWARE, self.wifi_firmware)
        self.wifi_hardware = values.get(Read.WIFI_HARDWARE, self.wifi_hardware)
        if (count := values.get(Read.PHYSICAL_IC_COUNT)) is not None:
            self.physical_ic_count = int(count)

    def observe_advertisement(self, found: frozenset[ProtocolId] | frozenset[tuple[int, int]], name: str = "") -> None:
        names = self.model.protocol_id_names
        if (names is None or name.startswith(names)) and found:
            self.protocol_ids = frozenset(ProtocolId(*pid) for pid in found)
        self.advertised = True

    def advertisement(self, manufacturer_data: Mapping[int, bytes], name: str = "") -> None:
        """Older lamps advertise no protocol ID, and some models' IDs count only under certain names. One already seen
        is never forgotten: an advertisement can arrive before HA merges the data that carries it, and a later one
        corrects the identity with a reload."""
        self.observe_advertisement(protocol_ids(manufacturer_data), name)

    @property
    def protocol_id(self) -> ProtocolId | None:
        if len(self.protocol_ids) > 1:
            raise ProtocolConflictError(f"the lamp reports protocol IDs {_written(self.protocol_ids)} at once")
        return next(iter(self.protocol_ids), None)

    def _known(self, value: IdentityValue) -> bool:
        if value is IdentityValue.PROTOCOL_ID:
            return self.advertised
        if value is IdentityValue.PHYSICAL_IC_COUNT:
            return self.physical_ic_count is not None
        return parse(getattr(self, value)) is not None

    @property
    def missing(self) -> list[str]:
        """The required values still unknown; the device is not ready, and nothing is sent, until this is empty."""
        return [
            f"{value.described} (from its advertisement)" if value is IdentityValue.PROTOCOL_ID else value.described
            for value in IdentityValue
            if value in required(self.model) and not self._known(value)
        ]

    @property
    def current(self) -> Model:
        """How to speak to the lamp now: the declared model while identity is being read, then the rules' outcome.
        ProtocolConflictError while the lamp reports two protocol IDs."""
        if self.missing:
            return self.model
        key = (
            self.firmware,
            self.hardware,
            self.wifi_firmware,
            self.wifi_hardware,
            self.physical_ic_count,
            self.protocol_ids,
            self.advertised,
        )
        if self._resolved is None or self._resolved[0] != key:
            model = resolve(
                self.model,
                self.firmware,
                self.hardware,
                self.protocol_id,
                advertised=self.advertised,
                wifi_firmware=self.wifi_firmware,
                wifi_hardware=self.wifi_hardware,
                lights=self.physical_ic_count,
            )
            self._resolved = (key, model)
        return self._resolved[1]


def _written(ids: frozenset[ProtocolId]) -> str:
    return " and ".join(str(pid) for pid in sorted(ids))
