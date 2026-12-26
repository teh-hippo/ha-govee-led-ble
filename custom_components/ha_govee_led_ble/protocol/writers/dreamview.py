"""Writer for the DreamView commands."""

from typing import Any

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE

Dreamview = load_generated_class("dreamview", "Dreamview")


def _command(command: str, body_type: Any, values: dict[str, Any]) -> bytes:
    """One command: its one-byte body fields, then zeros."""
    root = Dreamview()
    root.command = Dreamview.Command[command]
    body = child(body_type, root)
    for name, value in values.items():
        setattr(body, name, value)
    body.unknown_tail = bytes(BODY_SIZE - len(values))
    root.body = body
    return serialize_frame(root)


def switch(enabled: bool) -> bytes:
    return _command("switch", Dreamview.Flag, {"value": int(enabled)})


def saturation(percent: int) -> bytes:
    return _command("saturation", Dreamview.Flag, {"value": percent})


def sample_values(area: str, content: str, *, movie_first: bool) -> dict[str, Any]:
    contents = Dreamview.SampleContentMovieFirst if movie_first else Dreamview.SampleContent
    return {"area": Dreamview.SampleArea[area], "content": contents[content]}


def sample(area: str, content: str) -> bytes:
    return _command("sample", Dreamview.Sample, sample_values(area, content, movie_first=False))


def sound(enabled: bool, softness: int) -> bytes:
    return _command("sound", Dreamview.Sound, {"is_on": int(enabled), "softness": softness})


def member_brightness(position: int, level: int) -> bytes:
    return _command("member_brightness", Dreamview.MemberLevel, {"level": level, "position": position})


def member_connection(member: int, connected: bool) -> bytes:
    return _command("member_connections", Dreamview.MemberConnection, {"member": member, "connected": int(connected)})


def same_brightness(enabled: bool) -> bytes:
    root = Dreamview()
    root.command = Dreamview.Command.module
    body = child(Dreamview.ModuleState, root)
    body.setting = Dreamview.ModuleSetting.same_brightness
    flag = child(Dreamview.Flag, body)
    flag.value = int(enabled)
    flag.unknown_tail = bytes(BODY_SIZE - 2)  # after the setting and its value
    body.body = flag
    root.body = body
    return serialize_frame(root)
