"""The lamp's music effects and selection."""

from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from .. import music_labels
from ..music import BY_LAMP
from ..music_replies import MusicReading, described_music, sensitivity_alone
from ..vocab import RED, MusicCode, MusicMode

MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)


def selector(mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None, kept_colour: Rgb = RED) -> bytes:
    """Automatic colour still carries the colour last chosen."""
    wire, commands = schema_root("h605c"), schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp(int(commands.CommandOp.multi))
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = commands.MultiSub.music
    music = multi.sub_body = child(wire.MusicSelector, multi)
    music.mode_id = schema_root("selectors").MusicMode(mode_id)
    music.sensitivity = sensitivity
    if music.has_inline_style:
        music.style = int(calm)
        music.has_fixed_colour = int(colour is not None)
        music.rgb = rgb_node(music, colour or kept_colour)
    return serialize_frame(root)


def music_reply(data: Any) -> MusicReading:
    """Energetic is sent with nothing but its sensitivity."""
    reading = described_music(data)
    return sensitivity_alone(reading) if reading.mode == MusicCode.energetic else reading
