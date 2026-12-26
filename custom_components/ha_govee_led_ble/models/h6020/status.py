"""The lamp's combined read, which also carries its touch key."""

from ...protocol import load_generated_class
from ...protocol.frame import child, serialize_frame

_BULK = load_generated_class("bulk_status", "BulkStatus")


def combined_query() -> bytes:
    root = _BULK.TouchKeyQuery()
    root.body = child(_BULK.TouchKeyQueryBody, root)
    return serialize_frame(root)
