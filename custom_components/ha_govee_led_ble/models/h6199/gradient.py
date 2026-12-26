"""Whether colours blend between sections, offered as a choice."""

from ...protocol.writers import standard_commands
from ..product import Setting
from ..vocab import Register, SelectSpec

GRADIENT = Setting(
    "gradient",
    writer=standard_commands.gradual,
    spec=SelectSpec(Register.GRADUAL, (("off", 0), ("on", 1)), enabled_default=False),
)
