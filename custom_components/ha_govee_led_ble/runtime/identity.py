"""Identity gathered from replies and advertisements, and the revision it selects."""

from collections.abc import Mapping

from ..models.firmware_version import FirmwareVersion
from ..models.vocab import Model, Read, Revision, revision_for
from ..protocol.advertisement import parse_govee_advertisement


class Identity:
    """Replies hold until an unplanned disconnect or the next poll; until both are known the catch-all applies."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.fw: str | None = None
        self.hw: str | None = None
        self.protocol_ids: frozenset[tuple[int, int]] = frozenset()

    def update(self, values: Mapping[str, str]) -> None:
        self.fw = values.get("fw", self.fw)
        self.hw = values.get("hw", self.hw)

    def advertisement(self, manufacturer_data: Mapping[int, bytes]) -> None:
        if (parsed := parse_govee_advertisement(manufacturer_data)) is not None and parsed.protocol_ids:
            self.protocol_ids = parsed.protocol_ids

    def reset(self) -> None:
        self.fw = self.hw = None

    @property
    def missing(self) -> list[Read]:
        """Identity reads still without a usable reply."""
        values = {Read.FIRMWARE: self.fw, Read.HARDWARE: self.hw}
        return [
            read
            for read, value in values.items()
            if read in self.model.status.reads and FirmwareVersion.parse(value) is None
        ]

    @property
    def revision(self) -> Revision:
        if self.missing:
            return self.model.revisions[-1]
        return revision_for(self.model, self.fw, self.hw)
