"""How a model recognises a lamp and selects the protocol ID used by its rules."""

import re
from dataclasses import dataclass
from enum import StrEnum

from ..protocol.advertisement import ProtocolId
from .status import VERSION_READS, ConnectRead, Read
from .versions import parse

_BRANDED_NAME = re.compile(r"(?:ihoment|Govee|Minger|GBK)_(H[0-9A-Z]+)_[^_]+")
_GVH_SUFFIX = re.compile(r"[0-9A-Z]+", re.IGNORECASE | re.ASCII)
_COMPACT_GV_MIN_LENGTH = 10
_COMPACT_GVH_MIN_LENGTH = 11


def discovery_sku(name: str) -> str | None:
    """Parse a discovery name without deciding whether the SKU is registered."""
    if match := _BRANDED_NAME.fullmatch(name.rstrip("_")):
        return match[1]
    if name.startswith("GVH"):
        sku, separator, suffix = name[2:].partition("_")
        if separator:
            return sku.upper() if _GVH_SUFFIX.fullmatch(suffix) else None
        if len(name) >= _COMPACT_GVH_MIN_LENGTH:
            return sku[:5].upper()
    elif name.startswith("GV") and len(name) >= _COMPACT_GV_MIN_LENGTH:
        return f"H{name[2:6]}".upper()
    return None


def _pair(text: str) -> ProtocolId:
    family, code = text.split("/")
    return ProtocolId(int(family), int(code))


def product_identity(
    *,
    protocols: tuple[str, ...],
    versions: tuple[str, ...] = ("firmware", "hardware"),
    optional: tuple[str, ...] = (),
    query: str | None = None,
    hardware_wait_seconds: float | None = None,
    named: tuple[str, ...] = (),
    required_names: tuple[str, ...] = (),
    protocol_names: tuple[str, ...] | None = None,
    names_by_protocol: dict[str, tuple[str, ...]] | None = None,
    original_names: tuple[str, ...] = (),
    listed_only: bool = False,
    prefer_advertised: bool = False,
    original_below: str | None = None,
    unlisted_is_original: bool = False,
    configured_fallback: tuple[str, str, str] | None = None,
    synthetic_hardware_before: str | None = None,
    retry_unknown_firmware: bool = False,
) -> IdentityPolicy:
    """Build discovery and connection policy from a package's identity declaration."""
    routes: dict[tuple[str, ...], set[ProtocolId]] = {}
    if required_names:
        routes[required_names] = set(map(_pair, protocols))
    for pair, prefixes in (names_by_protocol or {}).items():
        routes.setdefault(prefixes, set()).add(_pair(pair))
    reads = tuple(
        ConnectRead(
            Read(key), optional=key in optional, reply_interval=hardware_wait_seconds if key == "hardware" else None
        )
        for key in dict.fromkeys((*versions, *optional))
    )
    if query:
        reads += (ConnectRead(Read(query)),)
    return IdentityPolicy(
        protocol_ids=frozenset(map(_pair, protocols)),
        reads=reads,
        prefer_advertised_protocol_id=prefer_advertised,
        protocol_id_names=named or protocol_names,
        protocol_routes=tuple((names, frozenset(ids)) for names, ids in routes.items()),
        original_controller_names=original_names,
        require_named_protocol_id=bool(named or routes),
        require_listed_protocol_id=listed_only,
        unlisted_protocol_id_is_original=unlisted_is_original,
        original_controller_below=_pair(original_below) if original_below else None,
        configured_identity_keys=configured_fallback,
        synthetic_hardware_before=synthetic_hardware_before,
        retry_unknown_optional_firmware=retry_unknown_firmware,
    )


def _original_name(name: str, prefix: str) -> bool:
    if not name.startswith(prefix) or not name[len(prefix) :].isalnum():
        return False
    compact = prefix.startswith("GV") and prefix[2:3].isdigit()
    return not compact or len(name) >= _COMPACT_GV_MIN_LENGTH


class ProtocolConflictError(ValueError):
    """No single admissible protocol ID can be selected."""


@dataclass(frozen=True)
class AdvertisedProtocols:
    """A complete observation. An empty set can explicitly select the original controller."""

    ids: frozenset[ProtocolId]
    allowed: frozenset[ProtocolId] | None = None


@dataclass(frozen=True)
class ProtocolSelection:
    reported: ProtocolId | None
    effective: ProtocolId | None

    @property
    def unlisted(self) -> bool:
        """Only a substitution with the newest listed ID needs a repair."""
        return self.effective is not None and self.effective != self.reported


@dataclass(frozen=True, kw_only=True)
class IdentityPolicy:
    protocol_ids: frozenset[ProtocolId]
    reads: tuple[ConnectRead, ...] = VERSION_READS
    prefer_advertised_protocol_id: bool = False
    protocol_id_names: tuple[str, ...] | None = None
    protocol_routes: tuple[tuple[tuple[str, ...], frozenset[ProtocolId]], ...] = ()
    original_controller_names: tuple[str, ...] = ()
    require_named_protocol_id: bool = False
    require_listed_protocol_id: bool = False
    unlisted_protocol_id_is_original: bool = False
    original_controller_below: ProtocolId | None = None
    configured_identity_keys: tuple[str, str, str] | None = None
    synthetic_hardware_before: str | None = None
    retry_unknown_optional_firmware: bool = False

    @property
    def accepts_original(self) -> bool:
        return not self.require_listed_protocol_id or (self.require_named_protocol_id and not self.protocol_routes)

    @property
    def queries_protocol(self) -> bool:
        return any(step.read is Read.PROTOCOL_ID for step in self.reads)

    def needs_protocol_query(self, observed: AdvertisedProtocols | None) -> bool:
        """Only a pairless observation can fall back to a query. Validate any advertised IDs together."""
        return self.queries_protocol and not (self.prefer_advertised_protocol_id and observed and observed.ids)

    def names_original_controller(self, name: str) -> bool:
        return any(_original_name(name, prefix) for prefix in self.original_controller_names)

    def accepts_discovery_name(self, name: str, *, has_protocol_id: bool) -> bool:
        if not name.startswith("GVH"):
            return True
        return has_protocol_id if self.protocol_id_names is None else "_" in name

    def hardware(self, firmware: str | None, hardware: str | None) -> str | None:
        limit = parse(self.synthetic_hardware_before)
        if limit and (version := parse(firmware)) and version < limit:
            return "1.00.00"
        return hardware

    def observe(self, sku: str, name: str, found: frozenset[ProtocolId], *, known: bool) -> AdvertisedProtocols | None:
        """None keeps the last observation. A pairless ordinary scan cannot erase a known pair."""
        allowed = None
        if self.protocol_routes:
            allowed = next((ids for prefixes, ids in self.protocol_routes if name.startswith(prefixes)), None)
            if not found or allowed is None or discovery_sku(name) != sku:
                return None
        names = self.protocol_id_names
        if self.original_controller_names:
            if self.names_original_controller(name):
                return AdvertisedProtocols(frozenset())
            prefix, _, rest = name.partition("_")
            candidate, _, suffix = rest.partition("_")
            if not names or prefix + "_" not in names or candidate != sku or not suffix.isalnum():
                return None
        if self.require_named_protocol_id and names and name.startswith(names) and not found:
            return None
        if (names is None or name.startswith(names)) and found:
            return AdvertisedProtocols(found, allowed)
        return None if known else AdvertisedProtocols(frozenset())

    def protocol(
        self, observed: AdvertisedProtocols | None, queried: ProtocolId | None, configured: ProtocolId | None
    ) -> ProtocolSelection:
        if self.needs_protocol_query(observed):
            return self.select(queried) if queried is not None else ProtocolSelection(None, None)
        if observed is None:
            if self.protocol_routes and configured not in self.protocol_ids:
                raise ProtocolConflictError(f"expected a listed protocol ID for this Bluetooth name, got {configured}")
            return self.select(configured)
        if len(observed.ids) > 1:
            written = " and ".join(str(pid) for pid in sorted(observed.ids))
            raise ProtocolConflictError(f"the lamp reports protocol IDs {written} at once")
        pair = next(iter(observed.ids), None)
        selection = self.select(pair)
        if observed.allowed is not None and pair not in observed.allowed:
            raise ProtocolConflictError(f"expected a listed protocol ID for this Bluetooth name, got {pair}")
        return selection

    def runs_original_controller(self, pair: ProtocolId) -> bool:
        if pair in self.protocol_ids:
            return False
        below = self.original_controller_below
        return self.unlisted_protocol_id_is_original or (
            below is not None and (pair.protocol_type < below.protocol_type or pair.protocol_code < below.protocol_code)
        )

    def select(self, pair: ProtocolId | None) -> ProtocolSelection:
        """Validate before substituting an ID for rules. Never substitute in diagnostics."""
        if pair in self.protocol_ids:
            return ProtocolSelection(pair, pair)
        if self.require_listed_protocol_id and (pair is not None or not self.accepts_original):
            raise ProtocolConflictError(f"expected a listed protocol ID, got {pair}")
        if pair is None or self.runs_original_controller(pair):
            return ProtocolSelection(pair, None)
        return ProtocolSelection(pair, max(self.protocol_ids))


class IdentityValue(StrEnum):
    """What the lamp is: its reported versions, protocol ID and installed light count."""

    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    WIFI_FIRMWARE = "wifi_firmware"
    WIFI_HARDWARE = "wifi_hardware"
    PROTOCOL_ID = "protocol_id"
    PHYSICAL_IC_COUNT = "physical_ic_count"
    CONFIGURED_STRINGS = "configured_strings"

    @property
    def described(self) -> str:
        if self is IdentityValue.PROTOCOL_ID:
            return "protocol ID"
        if self is IdentityValue.PHYSICAL_IC_COUNT:
            return "installed light count"
        if self is IdentityValue.CONFIGURED_STRINGS:
            return "configured strings"
        return f"{self.value.replace('wifi_', 'Wi-Fi ').replace('_', ' ')} version"
