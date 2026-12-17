"""Queries for base observations with explicitly ordered extra records."""

from collections.abc import Iterable

from .. import load_generated_class
from ..frame import child, serialize_frame

Bulk = load_generated_class("bulk_status", "BulkStatus")


def touch_key_query() -> bytes:
    root = Bulk.TouchKeyQuery()
    root.body = child(Bulk.TouchKeyQueryBody, root)
    return serialize_frame(root)


def query(domains: Iterable[str] = ()) -> bytes:
    """Keep the caller's selector order; the count is for extras, not base records."""
    root = Bulk.Query()
    root.body = child(Bulk.QueryBody, root)
    root.body.domains = [Bulk.Domain[name] for name in domains]
    root.body.num_domains = len(root.body.domains)
    root.body.padding = bytes(root.body.capacity - root.body.num_domains)
    return serialize_frame(root)
