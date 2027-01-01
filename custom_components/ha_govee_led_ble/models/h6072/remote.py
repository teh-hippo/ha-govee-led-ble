"""The lamp's own handheld remote, which it pairs so that only that remote controls the light."""

from ...protocol.writers.remote_pairing import leave, pair, query
from ..remote import Remote
from ..status import exactly_one, not_zero

REMOTE = Remote(
    query=query,
    write=pair,
    leave=leave,
    read_paired=not_zero,
    notice_paired=exactly_one,
    unanswered=False,
    wait=60.0,
    enabled_default=False,
)
