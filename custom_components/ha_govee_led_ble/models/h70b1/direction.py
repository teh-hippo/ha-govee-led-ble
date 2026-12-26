"""Which side the curtain's cable enters."""

from functools import partial

from ...protocol.writers import standard_commands
from ..product import Setting
from ..vocab import Register, SelectSpec

CURTAIN_DIRECTION = Setting(
    "curtain_direction",
    writer=partial(standard_commands.flag, "curtain_direction"),
    spec=SelectSpec(Register.CURTAIN_DIRECTION, (("right", 0), ("left", 1)), enabled_default=False),
)
