"""Installation and blending choices only this lamp offers."""

from functools import partial

from ...protocol.writers import camera_controls, standard_commands, standard_queries
from ..product import Setting
from ..status import exactly_one
from ..vocab import Register, SelectSpec

GRADIENT = Setting(
    "gradient",
    writer=standard_commands.gradual,
    query=standard_queries.gradual,
    is_on=exactly_one,
    spec=SelectSpec(
        Register.GRADUAL,
        (("off", 0), ("on", 1)),
        title="gradient",
        enabled_default=False,
        visible_default=True,
        reported_in=Register.GRADUAL,
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
    required=False,
)
STRIP_DIRECTION = Setting(
    "strip_direction",
    writer=partial(camera_controls.control, "strip_direction"),
    spec=SelectSpec(
        Register.STRIP_DIRECTION,
        (("clockwise", 0), ("anticlockwise", 1)),
        title="strip_direction",
        enabled_default=False,
        visible_default=True,
        reported_in=Register.STRIP_DIRECTION,
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
    required=False,
)
