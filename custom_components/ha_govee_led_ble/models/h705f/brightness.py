"""Whether brightness stays as set or the lamp adapts it."""

from functools import partial

from ...protocol.writers import standard_commands
from ..product import Setting
from ..vocab import Register, SelectSpec

BRIGHTNESS_MODE = Setting(
    "brightness_mode",
    writer=partial(standard_commands.flag, "brightness_mode"),
    spec=SelectSpec(Register.BRIGHTNESS_MODE, (("fixed", 1), ("smart", 2))),
    trusts_ack=True,
)
