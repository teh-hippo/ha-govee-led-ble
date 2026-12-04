"""Identity gathered from replies and advertisements, and the model settings its rules give."""

from collections.abc import Mapping

from ..models.versions import parse
from ..models.vocab import Model, Read, apply_rules
from ..protocol.advertisement import protocol_ids


class Identity:
    """Replies hold until an unplanned disconnect or the next poll."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.fw: str | None = None
        self.hw: str | None = None
        self.protocol_ids: frozenset[tuple[int, int]] = frozenset()

    def update(self, values: Mapping[str, str]) -> None:
        self.fw = values.get("fw", self.fw)
        self.hw = values.get("hw", self.hw)

    def advertisement(self, manufacturer_data: Mapping[int, bytes]) -> None:
        if found := protocol_ids(manufacturer_data):
            self.protocol_ids = found

    def reset(self) -> None:
        self.fw = self.hw = None

    @property
    def missing(self) -> list[Read]:
        """Identity reads still without a usable reply."""
        values = {Read.FIRMWARE: self.fw, Read.HARDWARE: self.hw}
        return [read for read, value in values.items() if read in self.model.status.reads and parse(value) is None]

    @property
    def current(self) -> Model:
        """The model as the identity known so far gives it; identity reads go out before that identity exists."""
        # shortcut: until identity is complete this is the model without its rules, so a scene requested then records
        # no expected mode and lists no scenes. Removed when readiness waits for identity (rebuild stage 3).
        return self.model if self.missing else self.resolved

    @property
    def resolved(self) -> Model:
        """The model with its rules applied; ValueError while a version they need is unknown."""
        return apply_rules(self.model, self.fw, self.hw)
