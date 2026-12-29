"""How a model recognises a lamp from its advertisements and selects the rules it runs."""

import re
from dataclasses import dataclass
from enum import StrEnum

from ..protocol.advertisement import ProtocolId
from .status import ConnectRead, Read

_BRANDED_NAME = re.compile(r"(?:ihoment|Govee|Minger|GBK)_(H[0-9A-Z]+)_[^_]+")
_GVH_SUFFIX = re.compile(r"[0-9A-Z]+", re.IGNORECASE | re.ASCII)
_COMPACT_GV_MIN_LENGTH = 10
_COMPACT_GVH_MIN_LENGTH = 11


def discovery_sku(name: str) -> str | None:
    """Parse a discovery name without deciding whether the SKU is registered."""
    if match := _BRANDED_NAME.fullmatch(name.rstrip("_")):
        return match[1]
    if name.startswith(("GVH", "GVR")):
        sku, separator, suffix = name[2:].partition("_")
        if separator:
            return sku.upper() if _GVH_SUFFIX.fullmatch(suffix) else None
        if len(name) >= _COMPACT_GVH_MIN_LENGTH:
            return sku[:5].upper()
    elif name.startswith("GV") and len(name) >= _COMPACT_GV_MIN_LENGTH:
        return f"H{name[2:6]}".upper()
    return None


class NameForm(StrEnum):
    """The Bluetooth name forms a lamp's identity rules tell apart."""

    BRANDED = "branded"  # ihoment_, Govee_ or Minger_
    GBK = "gbk"
    GVH_UNDERSCORE = "gvh_underscore"  # GVH or GVR, then the SKU and an underscore
    GVH_COMPACT = "gvh_compact"  # GVH or GVR without an underscore
    GV = "gv"


def name_form(name: str, sku: str) -> NameForm | None:
    """The form of a discovery name that carries this SKU; None for any other name."""
    if discovery_sku(name) != sku:
        return None
    if name.startswith("GBK_"):
        return NameForm.GBK
    if name.startswith(("ihoment_", "Govee_", "Minger_")):
        return NameForm.BRANDED
    if name.startswith(("GVH", "GVR")):
        return NameForm.GVH_UNDERSCORE if "_" in name else NameForm.GVH_COMPACT
    return NameForm.GV


class RejectReason(StrEnum):
    MISSING_PROTOCOL_ID = "missing_protocol_id"
    UNSUPPORTED_PROTOCOL_ID = "unsupported_protocol_id"
    UNSUPPORTED_NAME = "not_supported"

    @property
    def described(self) -> str:
        if self is RejectReason.UNSUPPORTED_NAME:
            return "unsupported Bluetooth name"
        return self.value.replace("_", " ").replace("protocol id", "protocol ID")


@dataclass(frozen=True)
class Advertised:
    """What the lamp's advertisements say: its last complete name, the first protocol ID record and whether the
    active scan window has finished."""

    name: str = ""
    pair: ProtocolId | None = None
    settled: bool = False


@dataclass(frozen=True)
class ProtocolRules:
    """The lamp runs the rules registered for `rules`, selected by the reported ID."""

    reported: ProtocolId
    rules: str


@dataclass(frozen=True)
class NameChosen:
    """The lamp runs the controller its SKU selects, because no qualifying protocol ID applies."""

    reported: ProtocolId | None = None


@dataclass(frozen=True)
class AwaitAdvertisement:
    """No protocol ID yet; the active scan window has not finished."""


@dataclass(frozen=True)
class Rejected:
    reason: RejectReason


type Decision = ProtocolRules | NameChosen | AwaitAdvertisement | Rejected


def awaiting(evidence: Advertised) -> AwaitAdvertisement | Rejected:
    """No ID: wait for the active scan, then give up."""
    return Rejected(RejectReason.MISSING_PROTOCOL_ID) if evidence.settled else AwaitAdvertisement()


def listed_rules(evidence: Advertised, protocols: tuple[str, ...]) -> Decision:
    """A listed ID selects its rules; any other ID is unsupported."""
    if (pair := evidence.pair) is None:
        return awaiting(evidence)
    if str(pair) in protocols:
        return ProtocolRules(pair, str(pair))
    return Rejected(RejectReason.UNSUPPORTED_PROTOCOL_ID)


def unnamed(evidence: Advertised) -> Decision:
    """A lamp whose rules depend on its name form: wait for a name, and refuse a name for another SKU."""
    return awaiting(evidence) if not evidence.name else Rejected(RejectReason.UNSUPPORTED_NAME)


class IdentityUnresolvedError(ValueError):
    """The lamp's advertisements select no rules: the ID is missing, unsupported or not yet seen."""


def connect_reads(
    *,
    versions: tuple[str, ...],
    optional: tuple[str, ...] = (),
    query: str | None = None,
    hardware_wait_seconds: float | None = None,
) -> tuple[ConnectRead, ...]:
    """The reads that say what the lamp is, in their order, on every connection."""
    reads = tuple(
        ConnectRead(
            Read(key),
            optional=key in optional,
            unless_known=False,
            reply_interval=hardware_wait_seconds if key == "hardware" else None,
        )
        for key in dict.fromkeys((*versions, *optional))
    )
    return (*reads, ConnectRead(Read(query), optional=False, unless_known=False)) if query else reads


def as_reported(_firmware: str | None, hardware: str | None) -> str | None:
    """The hardware version as the lamp reports it."""
    return hardware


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
