"""Writer for the standard "aa" status-query frame."""

from ...protocol_imports import load_generated_class
from ..frame import child, serialize_frame

Query = load_generated_class("standard_queries", "StandardQueries")


def query(domain: str, group: int = 0) -> bytes:
    """Query one domain by its block enum name; `group` selects a segment page."""
    root = Query()
    root.header = b"\xaa"
    root.domain = Query.Domain[domain]
    if root.domain == Query.Domain.segments:
        body = child(Query.SegmentQueryBody, root, 255)
        body.group = group
    elif root.domain == Query.Domain.colour_mode:
        body = child(Query.ColourModeQueryBody, root)
        body.selector = 0
    elif root.domain == Query.Domain.hardware:
        body = child(Query.HardwareQueryBody, root)
        body.selector = b"\x03"
    else:
        body = child(Query.ZeroBody, root)
    body.zeros = [0] * (17 if isinstance(body, Query.ZeroBody) else 16)
    root.body = body
    return serialize_frame(root)
