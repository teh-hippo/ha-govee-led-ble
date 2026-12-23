"""Writer for the standard "aa" status-query frame."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE
from . import low_blue_light as _low_blue_light

Query = load_generated_class("standard_queries", "StandardQueries")
Video = load_generated_class("video_settings", "VideoSettings")
Dreamview = load_generated_class("dreamview", "Dreamview")
PowerOn = load_generated_class("power_on", "PowerOn")
_ANY_GROUP_COUNT = 0xFF  # the model's schema checks the group when the frame is guarded


def query(domain: str, group: int = 0, colour_mode_selector: int = 0, setting: str = "", selector: int = 0) -> bytes:
    """Query one domain by its block enum name; `group` selects a segment page."""
    root = Query()
    root.domain = Query.Domain[domain]
    if root.domain in (Query.Domain.segments, Query.Domain.colour_segments):
        body = child(Query.SegmentQueryBody, root, _ANY_GROUP_COUNT)
        body.group = group
    elif root.domain == Query.Domain.colour_mode:
        body = child(Query.ColourModeQueryBody, root)
        body.selector = Query.ColourRequest(colour_mode_selector)
    elif root.domain == Query.Domain.power_on_behaviour:
        body = child(PowerOn.QueryBody, root)
        body.selector = PowerOn.Request(selector)
    elif root.domain == Query.Domain.low_blue_light:
        body = child(_low_blue_light.QueryBody, root)
    elif root.domain == Query.Domain.display_setting:
        body = child(Video.DisplaySettingQuery, root)
        body.setting = Video.DisplaySettingId[setting]
    elif root.domain == Query.Domain.dreamview_module:
        body = child(Dreamview.ModuleQuery, root)
        body.setting = Dreamview.ModuleSetting[setting]
    elif root.domain == Query.Domain.relative_brightness:
        body = child(Video.RelativeBrightnessQuery, root)
    elif root.domain == Query.Domain.hardware:
        body = child(Query.HardwareQueryBody, root)
    else:
        body = child(Query.ZeroBody, root)
    body.zeros = [0] * (BODY_SIZE - (0 if isinstance(body, Query.ZeroBody) else 1))  # after any one-byte selector
    root.body = body
    return serialize_frame(root)


def power() -> bytes:
    return query("power")


def projection() -> bytes:
    return query("projection")


def colour_mode() -> bytes:
    return query("colour_mode")


def flagged_colour_mode() -> bytes:
    return query("colour_mode", colour_mode_selector=Query.ColourRequest.flagged)


def segments(group: int) -> bytes:
    return query("segments", group=group)


def colour_segments(group: int) -> bytes:
    return query("colour_segments", group=group)


def gradual() -> bytes:
    return query("gradual")


def gradual_early() -> bytes:
    return query("gradual_early")


def power_on_behaviour() -> bytes:
    return query("power_on_behaviour")


def power_on_state() -> bytes:
    return query("power_on_behaviour", selector=PowerOn.Request.state)


def low_blue_light() -> bytes:
    return query("low_blue_light")
