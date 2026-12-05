"""Writer for the standard "aa" status-query frame."""

from .. import load_generated_class
from ..frame import child, serialize_frame
from ..transport import BODY_SIZE, QUERY_PREFIX

Query = load_generated_class("standard_queries", "StandardQueries")
Video = load_generated_class("video_settings", "VideoSettings")
_HARDWARE_SELECTOR = b"\x03"  # the schema's fixed contents for this query
_ANY_GROUP_COUNT = 0xFF  # the model's schema checks the group when the frame is guarded


def query(domain: str, group: int = 0, colour_mode_selector: int = 0, setting: str = "") -> bytes:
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
    elif root.domain == Query.Domain.display_setting:
        body = child(Video.DisplaySettingQuery, root)
        body.setting = Video.DisplaySettingId[setting]
    elif root.domain == Query.Domain.hardware:
        body = child(Query.HardwareQueryBody, root)
        body.selector = _HARDWARE_SELECTOR
    else:
        body = child(Query.ZeroBody, root)
    body.zeros = [0] * (BODY_SIZE - (0 if isinstance(body, Query.ZeroBody) else 1))  # after any one-byte selector
    root.body = body
    return serialize_frame(root)
