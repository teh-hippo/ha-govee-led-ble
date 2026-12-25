"""H6195 is asked for its protocol ID only when it does not advertise one."""

from ..identity import AdvertisedProtocols, IdentityPolicy


class Policy(IdentityPolicy):
    def needs_protocol_query(self, observed: AdvertisedProtocols | None) -> bool:
        return not (observed and observed.ids)
