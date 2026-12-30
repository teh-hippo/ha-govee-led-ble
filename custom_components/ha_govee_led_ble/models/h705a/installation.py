"""The recount of installed lights that this lamp offers on request."""

from ...protocol.frame import child, schema_root, serialize_frame
from ..actions import Action
from ..status import Read


def _refresh_installation() -> bytes:
    wire = schema_root("h705a")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.refresh_installation
    root.body.body = child(wire.RefreshInstallationCmd, root.body)
    return serialize_frame(root)


REFRESH_INSTALLATION = Action(
    "refresh_installation",
    _refresh_installation,
    then=(Read.PHYSICAL_IC_COUNT,),
    rearranges=False,
    button=True,
    confirm_start=False,
    upload=None,
)
