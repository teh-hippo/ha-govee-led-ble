"""Writer for the standard "aa" status-query frame."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE, QUERY_PREFIX

Query = load_generated_class("standard_queries", "StandardQueries")
Video = load_generated_class("video_settings", "VideoSettings")
Dreamview = load_generated_class("dreamview", "Dreamview")
PowerOn = load_generated_class("power_on", "PowerOn")
_HARDWARE_SELECTOR = b"\x03"  # the schemas' fixed contents for these queries
_EDGES_SELECTOR = b"\x01"
_POWER_ON_SELECTOR_2 = 2
_ANY_GROUP_COUNT = 0xFF  # the model's schema checks the group when the frame is guarded


def query(domain: str, group: int = 0, colour_mode_selector: int = 0, setting: str = "", selector: int = 0) -> bytes:
    """Query one domain by its block enum name; `group` selects a segment page."""
    root = Query()
    root.header = bytes((QUERY_PREFIX,))
    root.domain = Query.Domain[domain]
    if root.domain in (Query.Domain.segments, Query.Domain.colour_segments):
        body = child(Query.SegmentQueryBody, root, _ANY_GROUP_COUNT)
        body.group = group
    elif root.domain == Query.Domain.colour_mode:
        body = child(Query.ColourModeQueryBody, root)
        body.selector = colour_mode_selector
    elif root.domain == Query.Domain.power_on_behaviour:
        body = child(PowerOn.QueryBody, root)
        body.selector = selector
    elif root.domain == Query.Domain.display_setting:
        body = child(Video.DisplaySettingQuery, root)
        body.setting = Video.DisplaySettingId[setting]
    elif root.domain == Query.Domain.dreamview_module:
        body = child(Dreamview.ModuleQuery, root)
        body.setting = Dreamview.ModuleSetting[setting]
    elif root.domain == Query.Domain.relative_brightness:
        body = child(Video.RelativeBrightnessQuery, root)
        body.selector = _EDGES_SELECTOR
    elif root.domain == Query.Domain.hardware:
        body = child(Query.HardwareQueryBody, root)
        body.selector = _HARDWARE_SELECTOR
    else:
        body = child(Query.ZeroBody, root)
    body.zeros = [0] * (BODY_SIZE - (0 if isinstance(body, Query.ZeroBody) else 1))  # after any one-byte selector
    root.body = body
    return serialize_frame(root)


def colour_mode() -> bytes:
    return query("colour_mode")


def colour_mode_1() -> bytes:
    return query("colour_mode", colour_mode_selector=1)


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


def power_on_behaviour_2() -> bytes:
    return query("power_on_behaviour", selector=_POWER_ON_SELECTOR_2)
