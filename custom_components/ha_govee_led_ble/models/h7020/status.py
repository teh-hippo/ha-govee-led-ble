"""The order the H7020 is read in when it connects."""

from ..status import Read

ON_CONNECT = (Read.BRIGHTNESS, Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS)
