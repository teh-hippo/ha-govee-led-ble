"""Writer for the standard "aa" status-query frame."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE

Query = load_generated_class("standard_queries", "StandardQueries")
Video = load_generated_class("video_settings", "VideoSettings")
Dreamview = load_generated_class("dreamview", "Dreamview")
PowerOn = load_generated_class("power_on", "PowerOn")
_ANY_GROUP_COUNT = 0xFF  # the model's schema checks the group when the frame is guarded


def query(
    domain: str,
    group: int | None = None,
    colour_mode_selector: int | None = None,
    setting: str | None = None,
    selector: int | None = None,
) -> bytes:
    """Query one domain by its block enum name; a domain whose query carries a value must be given it."""
    root = Query()
    root.domain = Query.Domain[domain]
    if root.domain in (Query.Domain.segments, Query.Domain.colour_segments):
        body = child(Query.SegmentQueryBody, root, _ANY_GROUP_COUNT)
        assert group is not None
        body.group = group
    elif root.domain == Query.Domain.colour_mode:
        body = child(Query.ColourModeQueryBody, root)
        assert colour_mode_selector is not None
        body.selector = Query.ColourRequest(colour_mode_selector)
    elif root.domain == Query.Domain.power_on_behaviour:
        body = child(PowerOn.QueryBody, root)
        assert selector is not None
        body.selector = PowerOn.Request(selector)
    elif root.domain == Query.Domain.display_setting:
        body = child(Video.DisplaySettingQuery, root)
        assert setting is not None
        body.setting = Video.DisplaySettingId[setting]
    elif root.domain == Query.Domain.dreamview_module:
        body = child(Dreamview.ModuleQuery, root)
        assert setting is not None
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


def colour_mode() -> bytes:
    return query("colour_mode", colour_mode_selector=Query.ColourRequest.unflagged)


def flagged_colour_mode() -> bytes:
    return query("colour_mode", colour_mode_selector=Query.ColourRequest.flagged)


def segments(group: int) -> bytes:
    return query("segments", group=group)


def colour_segments(group: int) -> bytes:
    return query("colour_segments", group=group)


def gradual() -> bytes:
    return query("gradual")


def gradual_14() -> bytes:
    return query("gradual_14")


def power_on_behaviour() -> bytes:
    return query("power_on_behaviour", selector=PowerOn.Request.default_read)


def power_on_state() -> bytes:
    return query("power_on_behaviour", selector=PowerOn.Request.state)
