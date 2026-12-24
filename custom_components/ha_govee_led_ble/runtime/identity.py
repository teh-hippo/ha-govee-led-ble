"""Resolve a product from the lamp's replies and advertisements."""

from collections.abc import Mapping

from ..models.geometry import Geometry, SceneGroupLayout
from ..models.identity import AdvertisedProtocols, IdentityValue, ProtocolConflictError, ProtocolSelection
from ..models.product import Product, Resolved
from ..models.status import Read
from ..models.versions import parse
from ..protocol.advertisement import ProtocolId, protocol_ids

__all__ = ["Identity", "ProtocolConflictError"]


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Product) -> None:
        self.model = model
        self._firmware: str | None = None
        self._configured_firmware: str | None = None
        self._configured_hardware: str | None = None
        self._configured_protocol: ProtocolId | None = None
        self._hardware: str | None = None
        self.wifi_firmware: str | None = None
        self.wifi_hardware: str | None = None
        self._reported_wifi: dict[Read, str] = {}
        self.physical_ic_count: int | None = None
        self.configured_strings: int | None = None
        self.scene_groups: SceneGroupLayout = ()
        self._observation: AdvertisedProtocols | None = None
        self.queried_protocol_id: ProtocolId | None = None
        self._resolved: tuple[tuple[object, ...], Resolved] | None = None

    def configure(self, data: Mapping[str, object]) -> None:
        if not (keys := self.model.identity.configured_identity_keys):
            return
        firmware, hardware, protocol = (data.get(key) for key in keys)
        if isinstance(firmware, str) and parse(firmware):
            self._configured_firmware = firmware
        if isinstance(hardware, str) and parse(hardware):
            self._configured_hardware = hardware
        for pair in self.model.identity.protocol_ids:
            if protocol == str(pair):
                self._configured_protocol = pair

    @property
    def firmware(self) -> str | None:
        return self._firmware if self._firmware is not None else self._configured_firmware

    @firmware.setter
    def firmware(self, value: str | None) -> None:
        self._firmware = value

    @property
    def hardware(self) -> str | None:
        hardware = self._hardware if self._hardware is not None else self._configured_hardware
        return self.model.identity.hardware(self.firmware, hardware)

    @hardware.setter
    def hardware(self, value: str | None) -> None:
        self._hardware = value

    def update(self, values: Mapping[str, str]) -> None:
        if Read.FIRMWARE in values:
            self.firmware = values[Read.FIRMWARE]
        if (pair := values.get(Read.PROTOCOL_ID)) is not None:
            protocol_type, protocol_code = pair.split("/")
            self.queried_protocol_id = ProtocolId(int(protocol_type), int(protocol_code))
        if Read.HARDWARE in values:
            self.hardware = values[Read.HARDWARE]
        self.wifi_firmware = values.get(Read.WIFI_FIRMWARE, self.wifi_firmware)
        self.wifi_hardware = values.get(Read.WIFI_HARDWARE, self.wifi_hardware)
        for read in (Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE):
            if read in values:
                self._reported_wifi[read] = values[read]
        if (count := values.get(Read.PHYSICAL_IC_COUNT)) is not None:
            self.physical_ic_count = int(count)
        if (strings := values.get(Read.CONFIGURED_STRINGS)) is not None:
            self.configured_strings = int(strings)

    def video_observation_key(self) -> tuple[object, ...]:
        """Identify the inline layout and last reported revisions, even when optional reads go unanswered."""
        return (
            self.model.schema,
            self.protocol_id,
            self.firmware,
            self.hardware,
            self._reported_wifi.get(Read.WIFI_FIRMWARE),
            self._reported_wifi.get(Read.WIFI_HARDWARE),
        )

    def observe_advertisement(self, found: frozenset[ProtocolId] | frozenset[tuple[int, int]], name: str = "") -> None:
        ids = frozenset(ProtocolId(*pid) for pid in found)
        observation = self.model.identity.observe(
            self.model.sku, name, ids, known=self.advertised or self._configured_protocol is not None
        )
        if observation is not None:
            self._observation = observation

    @property
    def advertised(self) -> bool:
        return self._observation is not None

    @property
    def protocol_ids(self) -> frozenset[ProtocolId]:
        return self._observation.ids if self._observation is not None else frozenset()

    @property
    def needs_protocol_query(self) -> bool:
        return self.model.identity.needs_protocol_query(self._observation)

    @property
    def protocol_advertised(self) -> bool:
        return bool(self.protocol_ids) and not self.needs_protocol_query

    @property
    def protocol_known(self) -> bool:
        if self.needs_protocol_query:
            return self.queried_protocol_id is not None
        return self.advertised or self._configured_protocol is not None

    def advertisement(self, manufacturer_data: Mapping[int, bytes], name: str = "") -> None:
        """Incomplete advertisements
        preserve the last ID. A complete original-controller name explicitly supersedes it."""
        self.observe_advertisement(protocol_ids(manufacturer_data), name)

    @property
    def selection(self) -> ProtocolSelection:
        return self.model.identity.protocol(self._observation, self.queried_protocol_id, self._configured_protocol)

    @property
    def protocol_id(self) -> ProtocolId | None:
        return self.selection.reported

    @property
    def firmware_optional(self) -> bool:
        """Only an observed original controller can run without the later controller's firmware gates."""
        policy = self.model.identity
        return (
            bool(policy.original_controller_names)
            and self.advertised
            and all(policy.runs_original_controller(pair) for pair in self.protocol_ids)
        )

    def _known(self, value: IdentityValue) -> bool:
        if value is IdentityValue.PROTOCOL_ID:
            return self.protocol_known
        if value is IdentityValue.PHYSICAL_IC_COUNT:
            return self.physical_ic_count is not None
        if value is IdentityValue.CONFIGURED_STRINGS:
            return self.configured_strings is not None
        return parse(getattr(self, value)) is not None

    @property
    def missing(self) -> list[str]:
        """The required values still unknown; the device is not ready, and nothing is sent, until this is empty."""
        return [
            f"{value.described} (from its advertisement)"
            if value is IdentityValue.PROTOCOL_ID and not self.model.identity.queries_protocol
            else value.described
            for value in IdentityValue
            if Read(value.value) in self.model.required_reads
            and not self._known(value)
            and not (value is IdentityValue.FIRMWARE and self.firmware_optional)
        ]

    def resolve(self, *, installed: bool) -> Resolved:
        pair = self.selection.effective
        return self.model.resolve(
            protocol=str(pair) if pair is not None else None,
            advertised=pair is not None and self.protocol_advertised,
            firmware=self.firmware,
            hardware=self.hardware,
            wifi_firmware=self.wifi_firmware,
            wifi_hardware=self.wifi_hardware,
            lights=self.physical_ic_count if installed else None,
            configured_strings=self.configured_strings if installed else None,
            scene_groups=self.scene_groups if installed else (),
        )

    def factory_geometry(self) -> Geometry:
        return self.resolve(installed=False).geometry

    @property
    def current(self) -> Resolved:
        """Resolve again only when a fact used by the product changes."""
        key = (
            self.firmware,
            self.hardware,
            self.wifi_firmware,
            self.wifi_hardware,
            self.physical_ic_count,
            self.configured_strings,
            self.scene_groups,
            self.protocol_id,
            self.protocol_known,
            self.protocol_advertised,
        )
        if self._resolved is None or self._resolved[0] != key:
            self._resolved = (key, self.resolve(installed=True))
        return self._resolved[1]
