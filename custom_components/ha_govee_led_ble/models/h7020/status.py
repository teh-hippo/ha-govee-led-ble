"""The order the H7020 is read in when it connects."""

from ..status import ConnectRead, Read

ON_CONNECT = (
    ConnectRead(Read.BRIGHTNESS),
    ConnectRead(Read.GRADUAL, optional=True),
    ConnectRead(Read.POWER),
    ConnectRead(Read.COLOUR_MODE),
)
