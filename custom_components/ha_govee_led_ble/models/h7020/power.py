"""After an outage these bulbs either remember their power or do not."""

from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import standard_queries
from ..product import Setting
from ..vocab import Register, SwitchSpec

_TAIL = 16  # zero bytes after the value


def _remember(value: int) -> bytes:
    wire = schema_root("h7020")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.power_on_behaviour
    root.body.body = child(wire.BooleanSetting, root.body)
    root.body.body.enabled, root.body.body.unknown_tail = value, bytes(_TAIL)
    return serialize_frame(root)


POWER_MEMORY = Setting(
    "power_on_behaviour",
    writer=_remember,
    query=standard_queries.power_on_behaviour,
    spec=SwitchSpec(
        Register.POWER_ON_BEHAVIOUR,
        registered_as="power_off_memory",
        visible_default=True,
        reported_in=Register.POWER_ON_BEHAVIOUR,
    ),
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
    required=False,
)
