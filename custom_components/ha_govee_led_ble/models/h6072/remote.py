"""The lamp's own handheld remote, which it pairs so that only that remote controls the light."""

from ...protocol.writers.remote_pairing import leave, pair, query
from ..remote import Remote
from ..status import not_zero, one_or_zero

REMOTE = Remote(
    query=query,
    write=pair,
    leave=leave,
    read_paired=not_zero,
    notice_paired=one_or_zero,
    unanswered=False,
    wait=60.0,
    enabled_default=False,
)
