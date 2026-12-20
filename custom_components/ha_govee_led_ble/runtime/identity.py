"""What the lamp is, learned from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping
from dataclasses import replace

from ..models.geometry import SceneGroupLayout
from ..models.registry import discovery_model_from_ble_name
from ..models.versions import parse
from ..models.vocab import (
    Geometry,
    IdentityValue,
    Model,
    ProtocolConflictError,
    ProtocolId,
    Read,
    required,
    resolve,
    resolve_rules,
)
from ..protocol.advertisement import protocol_ids

_COMPACT_NAME_PREFIX = "GV"  # GV, then the SKU digits without its H
_COMPACT_NAME_MIN_LENGTH = 10  # the reference drops a shorter compact name


def _original_name(name: str, prefix: str) -> bool:
    """A complete original-controller name: the prefix, then a suffix; a compact name needs its full length."""
    if not name.startswith(prefix) or not name[len(prefix) :].isalnum():
        return False
    compact = prefix.startswith(_COMPACT_NAME_PREFIX) and prefix[len(_COMPACT_NAME_PREFIX) :][:1].isdigit()
    return not compact or len(name) >= _COMPACT_NAME_MIN_LENGTH


__all__ = ["Identity", "ProtocolConflictError"]


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.firmware: str | None = None
        self._hardware: str | None = None
        self.wifi_firmware: str | None = None
        self.wifi_hardware: str | None = None
        self._reported_wifi: dict[Read, str] = {}
        self.physical_ic_count: int | None = None
        self.configured_strings: int | None = None
        self.scene_groups: SceneGroupLayout = ()
        self.protocol_ids: frozenset[ProtocolId] = frozenset()
        self._route_ids = model.protocol_ids
        self.queried_protocol_id: ProtocolId | None = None
        self.advertised = False  # an advertisement has been seen, so `protocol_ids` is known
        self._resolved: tuple[tuple[object, ...], Model] | None = None

    def configure(self, data: Mapping[str, object]) -> None:
        if not (keys := self.model.configured_identity_keys):
            return
        firmware, hardware, protocol = (data.get(key) for key in keys)
        if isinstance(firmware, str) and parse(firmware):
            self.firmware = firmware
        if isinstance(hardware, str) and parse(hardware):
            self.hardware = hardware
        for pair in self.model.protocol_ids:
            if protocol == str(pair):
                self.protocol_ids, self.advertised = frozenset({pair}), True

    @property
    def hardware(self) -> str | None:
        limit = parse(self.model.synthetic_hardware_before)
        if limit and (firmware := parse(self.firmware)) and firmware < limit:
            return "1.00.00"
        return self._hardware

    @hardware.setter
    def hardware(self, value: str | None) -> None:
        self._hardware = value

    def update(self, values: Mapping[str, str]) -> None:
        self.firmware = values.get(Read.FIRMWARE, self.firmware)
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
        if routes := self.model.protocol_routes:
            allowed = next((ids for prefixes, ids in routes if name.startswith(prefixes)), None)
            if not found or allowed is None or discovery_model_from_ble_name(name) != self.model.sku:
                return
            self._route_ids = allowed
        names = self.model.protocol_id_names
        if originals := self.model.original_controller_names:
            if any(_original_name(name, prefix) for prefix in originals):
                self.protocol_ids = frozenset()
                self.advertised = True
                return
            prefix, _, rest = name.partition("_")
            sku, _, suffix = rest.partition("_")
            if not names or prefix + "_" not in names or sku != self.model.sku or not suffix.isalnum():
                return
        if self.model.require_named_protocol_id and names and name.startswith(names) and not found:
            return  # neither establish an identity nor discard one established by an earlier complete observation
        if (names is None or name.startswith(names)) and found:
            self.protocol_ids = frozenset(ProtocolId(*pid) for pid in found)
        self.advertised = True

    def advertisement(self, manufacturer_data: Mapping[int, bytes], name: str = "") -> None:
        """Incomplete advertisements
        preserve the last ID. A complete original-controller name explicitly supersedes it."""
        self.observe_advertisement(protocol_ids(manufacturer_data), name)

    @property
    def protocol_id(self) -> ProtocolId | None:
        if Read.PROTOCOL_ID in self.model.reads:
            if self.queried_protocol_id is not None:
                self.model.check_protocol(self.queried_protocol_id)
            return self.queried_protocol_id
        if len(self.protocol_ids) > 1:
            raise ProtocolConflictError(f"the lamp reports protocol IDs {_written(self.protocol_ids)} at once")
        pair = next(iter(self.protocol_ids), None)
        self.model.check_protocol(pair)
        if self.model.protocol_routes and pair is not None and pair not in self._route_ids:
            raise ProtocolConflictError(f"expected a listed protocol ID for this Bluetooth name, got {pair}")
        return pair

    @property
    def firmware_optional(self) -> bool:
        """Only an observed original controller can run without the later controller's firmware gates."""
        original = all(self.model.runs_original_controller(pair) for pair in self.protocol_ids)
        return bool(self.model.original_controller_names) and self.advertised and original

    def _known(self, value: IdentityValue) -> bool:
        if value is IdentityValue.PROTOCOL_ID:
            if Read.PROTOCOL_ID in self.model.reads:
                return self.queried_protocol_id is not None
            return self.advertised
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
            if value is IdentityValue.PROTOCOL_ID and Read.PROTOCOL_ID not in self.model.reads
            else value.described
            for value in IdentityValue
            if value in required(self.model)
            and not self._known(value)
            and not (value is IdentityValue.FIRMWARE and self.firmware_optional)
        ]

    def factory_geometry(self) -> Geometry:
        return resolve_rules(
            self.model,
            self.firmware,
            self.hardware,
            self.protocol_id,
            advertised=self.advertised or self.queried_protocol_id is not None,
            wifi_firmware=self.wifi_firmware,
            wifi_hardware=self.wifi_hardware,
        ).geometry

    @property
    def current(self) -> Model:
        """How to speak to the lamp now: the declared model while identity is being read, then the rules' outcome.
        ProtocolConflictError while the lamp reports two protocol IDs."""
        if self.model.require_listed_protocol_id:
            _ = self.protocol_id
        if self.missing:
            return self.model
        key = (
            self.firmware,
            self.hardware,
            self.wifi_firmware,
            self.wifi_hardware,
            self.physical_ic_count,
            self.configured_strings,
            self.scene_groups,
            self.protocol_ids,
            self.advertised,
            self.queried_protocol_id,
        )
        if self._resolved is None or self._resolved[0] != key:
            model = resolve(
                self.model,
                self.firmware,
                self.hardware,
                self.protocol_id,
                advertised=self.advertised or self.queried_protocol_id is not None,
                wifi_firmware=self.wifi_firmware,
                wifi_hardware=self.wifi_hardware,
                lights=self.physical_ic_count,
                configured_strings=self.configured_strings,
            )
            if model.scene_groups_enabled:
                model = replace(model, scene_groups=self.scene_groups)
            self._resolved = (key, model)
        return self._resolved[1]


def _written(ids: frozenset[ProtocolId]) -> str:
    return " and ".join(str(pid) for pid in sorted(ids))
