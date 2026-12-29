"""The order the H7020 is read in when it connects."""

from ..status import ConnectRead, Read

ON_CONNECT = (
    ConnectRead(Read.BRIGHTNESS, optional=False, unless_known=False),
    ConnectRead(Read.POWER, optional=False, unless_known=False),
    ConnectRead(Read.COLOUR_MODE, optional=False, unless_known=False),
)
