"""Video mode as the H6199 reports and accepts it."""

from collections.abc import Mapping
from typing import Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..vocab import VideoContract, VideoSettings, WhiteBalanceGains


def _observe(reply: Any) -> Mapping[str, object]:
    """Only saturation and sound are normalised; the rest is kept as reported, because a later write repeats it."""
    capture = reply.capture
    return {
        "whole_screen": bool(capture) if capture in (0, 1) else capture,
        "saturation": min(PERCENT_MAX, max(1, reply.saturation)),
        "sound_effects": reply.sound_effects == 1,
        "softness": reply.softness,
        "brightness": reply.brightness,
    }


def _compose(source: int, settings: VideoSettings) -> bytes:
    wire = schema_root("h6199")
    commands = schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = commands.CommandOp.multi
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = commands.MultiSub.video
    video = multi.sub_body = child(wire.VideoCommand, multi)
    video.capture = int(settings.whole_screen)
    video.source = schema_root("selectors").VideoSource(source)
    video.saturation = settings.saturation
    video.sound_effects = int(settings.sound_effects)
    video.softness = settings.softness & 0xFF
    video.brightness = settings.brightness & 0xFF
    return serialize_frame(root)


VIDEO = VideoContract(
    observe=_observe,
    compose=_compose,
    saturation=(1, PERCENT_MAX),
    softness=(1, PERCENT_MAX),
    brightness=(1, PERCENT_MAX),
)
DEFAULTS = VideoSettings(whole_screen=True)
WHITE_BALANCE_GAINS = tuple(
    WhiteBalanceGains(red, blue)
    for red, blue in (
        (7, 10),
        (8, 8),
        (9, 5),
        (10, 8),
        (10, 6),
        (11, 6),
        (12, 7),
        (12, 6),
        (13, 5),
        (13, 3),
        (14, 5),
        (14, 3),
        (15, 4),
        (15, 3),
        (16, 5),
        (16, 4),
        (16, 3),
        (18, 6),
        (18, 4),
        (21, 5),
    )
)
