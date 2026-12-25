"""How H6159 tells its two controllers apart."""

from typing import ClassVar

from ...protocol.advertisement import ProtocolId
from ..identity import IdentityPolicy


class Policy(IdentityPolicy):
    retries_unknown_firmware: ClassVar[bool] = True

    def runs_original_controller(self, pair: ProtocolId) -> bool:
        return pair not in self.protocol_ids
