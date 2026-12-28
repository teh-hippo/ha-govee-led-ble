"""Reviewed differences, ungraded records and unresolved identities in the rebuild baseline.

KNOWN_FAILURES lists the cases the rebuild's model does not yet reproduce, as (sku, label prefix, name prefix, kind,
reason), one module per model or range of models. Remove one when fixed: each is strict, so a fixed case fails until
its line is gone. The kind is the difference the reason predicts: "differs" (other bytes), "refused" (master sent it)
or "extra" (master refused or never granted it). A leading "=" on a label or name requires an exact match instead of
a prefix match.
"""

from . import (
    h1,
    h60a1_h60b2,
    h66a0_h8604,
    h600a_h605c,
    h612a_h61f5,
    h6072_h6099,
    h6102,
    h6117,
    h6125,
    h6127,
    h6138_h6182,
    shared,
    soft_style,
)
from .admission import NOT_READY_PINNED
from .reasons import Failure
from .reference_frames import REFERENCE_FRAMES
from .ungraded import UNGRADED

__all__ = ["KNOWN_FAILURES", "NOT_READY_PINNED", "REFERENCE_FRAMES", "UNGRADED"]

KNOWN_FAILURES: tuple[Failure, ...] = (
    *h1.FAILURES,
    *h600a_h605c.FAILURES,
    *h6072_h6099.FAILURES,
    *h60a1_h60b2.FAILURES,
    *h6102.FAILURES,
    *h6117.FAILURES,
    *h6125.FAILURES,
    *h6127.FAILURES,
    *h612a_h61f5.FAILURES,
    *h6138_h6182.FAILURES,
    *h66a0_h8604.FAILURES,
    *shared.FAILURES,
    *soft_style.FAILURES,
)
