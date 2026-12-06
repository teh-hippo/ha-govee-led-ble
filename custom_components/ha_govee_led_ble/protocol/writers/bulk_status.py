"""Queries for base observations with explicitly requested setting records."""

from collections.abc import Iterable

from .. import load_generated_class
from ..frame import child, serialize_frame

Bulk = load_generated_class("bulk_status", "BulkStatus")
_QUERY_CAPACITY = 16


def query(domains: Iterable[str] = ()) -> bytes:
    root = Bulk.Query()
    root.header = b"\xac"
    root.body = child(Bulk.QueryBody, root)
    root.body.command = b"\x03"
    root.body.domains = [Bulk.Domain[name] for name in domains]
    root.body.num_domains = len(root.body.domains)
    root.body.padding = bytes(_QUERY_CAPACITY - root.body.num_domains)
    return serialize_frame(root)
