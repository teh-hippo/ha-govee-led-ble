"""How H6102 is recognised, including versions its config entry already holds."""

from collections.abc import Mapping

from ..identity import ConfiguredIdentity, IdentityPolicy
from ..versions import parse

_FIRST_REPORTED_HARDWARE = "1.01.20"  # firmware from which the hardware version can be trusted
_FIRST_HARDWARE = "1.00.00"


class Policy(IdentityPolicy):
    def hardware(self, firmware: str | None, hardware: str | None) -> str | None:
        limit, version = parse(_FIRST_REPORTED_HARDWARE), parse(firmware)
        return _FIRST_HARDWARE if limit and version and version < limit else hardware

    def configured(self, data: Mapping[str, object]) -> ConfiguredIdentity:
        firmware, hardware, protocol = (data.get(f"h6102_{key}") for key in ("app_firmware", "app_hardware", "pact"))
        return ConfiguredIdentity(
            firmware if isinstance(firmware, str) and parse(firmware) else None,
            hardware if isinstance(hardware, str) and parse(hardware) else None,
            next((pair for pair in self.protocol_ids if protocol == str(pair)), None),
        )

    def accepts_known_version(self, version: str | None) -> bool:
        return version is not None
