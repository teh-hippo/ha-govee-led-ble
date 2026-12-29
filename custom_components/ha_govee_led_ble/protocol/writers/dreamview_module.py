"""Module-addressed DreamView commands and queries."""

from typing import Any

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE, COMMAND_PREFIX, QUERY_PREFIX
from .dreamview import Dreamview, sample_values

Module = load_generated_class("dreamview_module", "DreamviewModule")
MusicGroup = load_generated_class("music_group", "MusicGroup")


def _root(header: int, setting: str, body_type: Any, schema: Any) -> Any:
    root = schema()
    root.header = header
    root.body = child(body_type, root)
    root.body.setting = Module.Selector[setting]
    return root


def query(setting: str, *, music_group: bool) -> bytes:
    schema = MusicGroup if music_group else Module
    root = _root(QUERY_PREFIX, setting, schema.Query, schema)
    size = BODY_SIZE - 1
    if root.body.setting == Module.Selector.switch and not music_group:
        root.body.group_id = Module.Query.fixed_group_id
        size -= len(root.body.group_id)
    root.body.zeros = [0] * size
    return serialize_frame(root)


def _command(setting: str, body_type: Any, *, schema: Any, **fields: Any) -> bytes:
    root = _root(COMMAND_PREFIX, setting, schema.Command, schema)
    body = child(body_type, root.body)
    for key, value in fields.items():
        setattr(body, key, value)
    body.unknown_tail = bytes(BODY_SIZE - 1 - len(fields))
    root.body.body = body
    return serialize_frame(root)


def switch(enabled: bool, *, music_group: bool) -> bytes:
    if music_group:
        return _command("switch", Dreamview.Flag, schema=MusicGroup, value=int(enabled))
    return _command(
        "switch", Module.SwitchWrite, schema=Module, value=int(enabled), group_id=Module.SwitchWrite.group_id
    )


def member_brightness(position: int, level: int) -> bytes:
    return _command("brightness", Dreamview.MemberLevel, schema=Module, level=level, position=position)


def member_connection(member: int, connected: bool) -> bytes:
    return _command("members", Dreamview.MemberConnection, schema=Module, member=member, connected=int(connected))


def saturation(percent: int) -> bytes:
    return _command("saturation", Dreamview.Flag, schema=Module, value=percent)


def sample(area: str, content: str, *, movie_first: bool) -> bytes:
    return _command("sample", Dreamview.Sample, schema=Module, **sample_values(area, content, movie_first=movie_first))


def sound(enabled: bool, softness: int) -> bytes:
    return _command("sound", Dreamview.Sound, schema=Module, is_on=int(enabled), softness=softness)
