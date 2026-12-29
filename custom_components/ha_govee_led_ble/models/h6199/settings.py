"""Installation and blending choices only this lamp offers."""

from functools import partial

from ...protocol.writers import camera_controls, standard_commands
from ..product import Setting
from ..vocab import Register, SelectSpec

GRADIENT = Setting(
    "gradient",
    writer=standard_commands.gradual,
    spec=SelectSpec(Register.GRADUAL, (("off", 0), ("on", 1)), enabled_default=False, visible_default=True),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
)
STRIP_DIRECTION = Setting(
    "strip_direction",
    writer=partial(camera_controls.control, "strip_direction"),
    spec=SelectSpec(
        Register.STRIP_DIRECTION, (("clockwise", 0), ("anticlockwise", 1)), enabled_default=False, visible_default=True
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
)
