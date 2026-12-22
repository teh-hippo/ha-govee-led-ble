"""Music selection as the H8604 accepts it."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame


def selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    wire = schema_root("h8604")
    commands = schema_root("standard_commands")
    modes = schema_root("selectors").MusicMode
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp(int(commands.CommandOp.multi))
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = commands.MultiSub.music
    music = multi.sub_body = child(wire.MusicCommand, multi)
    music.mode_id = modes(mode_id)
    music.sensitivity = sensitivity
    music.style = int(calm)
    music.zero = b"\0"
    music.has_fixed_colour = int(colour is not None)
    music.rgb = rgb_node(music, colour or (0, 0, 0))
    return serialize_frame(root)
