"""The recount of installed lights that this lamp offers on request."""

from functools import partial

from ...protocol.writers import standard_commands
from ..actions import Action
from ..status import Read

REFRESH_INSTALLATION = Action(
    "refresh_installation",
    partial(standard_commands.signal, "refresh_installation"),
    then=(Read.PHYSICAL_IC_COUNT,),
)
