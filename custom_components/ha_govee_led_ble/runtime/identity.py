"""Resolve a product from the lamp's replies and advertisements."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from ..models.geometry import Geometry, SceneGroupLayout
from ..models.identity import (
    Advertised,
    AwaitAdvertisement,
    Decision,
    IdentityUnresolvedError,
    IdentityValue,
    NameChosen,
    Rejected,
    discovery_sku,
    name_form,
)
from ..models.product import Product, Resolved
from ..models.status import ConnectRead, Read, ReadName
from ..models.versions import parse
from ..protocol.advertisement import ProtocolId, protocol_id

__all__ = ["COUNT_FALLBACK", "Identity", "IdentityChangedError", "IdentityUnresolvedError"]

# A count to use only while none is known, from a reply whose count could not be read.
COUNT_FALLBACK = "physical_ic_count_fallback"


class IdentityChangedError(IdentityUnresolvedError):
    """The lamp's advertisements changed the rules it runs while a write was under way."""


def _name_key(name: str) -> tuple[str | None, object]:
    sku = discovery_sku(name)
    return sku, name_form(name, sku) if sku else None


class Identity:
    """A fact about the lamp, not the connection: a disconnect never clears it, and each new connection reads it."""

    def __init__(self, model: Product) -> None:
        self.model = model
        self.firmware: str | None = None
        self._hardware: str | None = None
        self.wifi_firmware: str | None = None
        self.wifi_hardware: str | None = None
        self._reported_wifi: dict[ReadName, str] = {}
        self.physical_ic_count: int | None = None
        self.count_replies = 0
        self.configured_strings: int | None = None
        self.scene_groups: SceneGroupLayout = ()
        self._more_sections: tuple[object, ...] | None = None  # the versions whose pages proved it
        self.choice_generation = 0
        self._identified = model.identified(Advertised())
        self._resolved: tuple[tuple[object, ...], Resolved] | None = None

    @property
    def hardware(self) -> str | None:
        return self.model.hardware(self.firmware, self._hardware)

    @hardware.setter
    def hardware(self, value: str | None) -> None:
        self._hardware = value

    def update(self, values: Mapping[str, str]) -> None:
        if Read.FIRMWARE in values:
            self.firmware = values[Read.FIRMWARE]
        if Read.HARDWARE in values:
            self.hardware = values[Read.HARDWARE]
        self.wifi_firmware = values.get(Read.WIFI_FIRMWARE, self.wifi_firmware)
        self.wifi_hardware = values.get(Read.WIFI_HARDWARE, self.wifi_hardware)
        for read in (Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE):
            if read in values:
                self._reported_wifi[read] = values[read]
        if (count := values.get(Read.PHYSICAL_IC_COUNT)) is not None:
            self.physical_ic_count = int(count)
        elif (fallback := values.get(COUNT_FALLBACK)) is not None and self.physical_ic_count is None:
            self.physical_ic_count = int(fallback)
        if Read.PHYSICAL_IC_COUNT in values or COUNT_FALLBACK in values:
            self.count_replies += 1
        if (strings := values.get(Read.CONFIGURED_STRINGS)) is not None:
            self.configured_strings = int(strings)

    @property
    def _versions(self) -> tuple[object, ...]:
        return self.decision, self.firmware, self.hardware

    @property
    def sends_more_sections(self) -> bool:
        return self._more_sections == self._versions

    def saw_more_sections(self) -> None:
        self._more_sections = self._versions

    def video_observation_key(self) -> tuple[object, ...]:
        """Identify the inline layout and last reported revisions, even when optional reads go unanswered."""
        return (
            self.model.schema,
            self.decision,
            self.firmware,
            self.hardware,
            self._reported_wifi.get(Read.WIFI_FIRMWARE),
            self._reported_wifi.get(Read.WIFI_HARDWARE),
        )

    @property
    def advertised(self) -> Advertised:
        return self._identified.evidence

    def observe(self, pair: ProtocolId | None, name: str = "") -> None:
        """An advertisement with an ID replaces the pair and ends the wait for one; one without keeps it only while
        the name form stays the same. A name for another form or SKU starts over."""
        evidence = self.advertised
        if name and discovery_sku(name) is not None:
            if evidence.name and _name_key(name) != _name_key(evidence.name):
                evidence = Advertised()
            evidence = replace(evidence, name=name)
        if pair is not None:
            evidence = replace(evidence, pair=ProtocolId(*pair), settled=True)
        self._evidence(evidence)

    def advertisement(self, manufacturer_data: Mapping[int, bytes], name: str = "") -> None:
        self.observe(protocol_id(manufacturer_data), name)

    def settle(self) -> None:
        """The active scan window has finished without a protocol ID."""
        self._evidence(replace(self.advertised, settled=True))

    def _evidence(self, evidence: Advertised) -> None:
        if evidence == self.advertised:
            return
        before = self._identified.decision
        self._identified = self.model.identified(evidence)
        if self._identified.decision != before:
            self.choice_generation += 1

    @property
    def decision(self) -> Decision:
        return self._identified.decision

    @property
    def protocol_id(self) -> ProtocolId | None:
        """The reported pair, for diagnostics; rules come from the decision."""
        return self.advertised.pair

    def unresolved(self) -> str | None:
        """Why the advertisements select no rules, or None once they do."""
        match self.decision:
            case Rejected(reason=reason):
                return reason.described
            case AwaitAdvertisement():
                return "protocol ID (from its advertisement)"
        return None

    def guard(self, generation: int) -> Callable[[], None]:
        """Refuse every further write once the rules the frames were built for no longer apply."""

        def check() -> None:
            if self.choice_generation != generation:
                raise IdentityChangedError(f"{self.model.sku} changed protocol rules during the write")

        return check

    def _known(self, value: IdentityValue) -> bool:
        if value is IdentityValue.PHYSICAL_IC_COUNT:
            return self.physical_ic_count is not None
        if value is IdentityValue.CONFIGURED_STRINGS:
            return self.configured_strings is not None
        return parse(getattr(self, value)) is not None

    @property
    def missing(self) -> list[str]:
        """The required values still unknown; the device is not ready, and nothing is sent, until this is empty."""
        if (reason := self.unresolved()) is not None:
            return [reason]
        required = self.model.required_reads_for(name_chosen=isinstance(self.decision, NameChosen))
        return [
            value.described
            for value in IdentityValue
            if value is not IdentityValue.PROTOCOL_ID and value.value in required and not self._known(value)
        ]

    @property
    def identity_reads(self) -> tuple[ConnectRead, ...]:
        return self.model.reads_for(name_chosen=isinstance(self.decision, NameChosen))

    def resolve(self, *, installed: bool) -> Resolved:
        return self.model.resolve(
            self._identified,
            firmware=self.firmware,
            hardware=self.hardware,
            wifi_firmware=self.wifi_firmware,
            wifi_hardware=self.wifi_hardware,
            lights=self.physical_ic_count if installed else None,
            configured_strings=self.configured_strings if installed else None,
            sends_more_sections=installed and self.sends_more_sections,
            scene_groups=self.scene_groups if installed else (),
        )

    def factory_geometry(self) -> Geometry:
        return self.resolve(installed=False).geometry

    @property
    def current(self) -> Resolved:
        """Resolve again only when a fact used by the product changes; never keep rules the lamp no longer runs."""
        if (reason := self.unresolved()) is not None:
            self._resolved = None
            raise IdentityUnresolvedError(f"{self.model.sku}: {reason}")
        key = (
            self.firmware,
            self.hardware,
            self.wifi_firmware,
            self.wifi_hardware,
            self.physical_ic_count,
            self.configured_strings,
            self.scene_groups,
            self.sends_more_sections,
            self.decision,
        )
        if self._resolved is None or self._resolved[0] != key:
            self._resolved = (key, self.resolve(installed=True))
        return self._resolved[1]
