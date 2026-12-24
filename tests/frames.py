"""Fixed-size lamp messages independent of the production codecs."""

from functools import reduce
from operator import xor


def frame(*parts: int | bytes) -> bytes:
    body = b"".join(bytes([part]) if isinstance(part, int) else part for part in parts).ljust(19, b"\0")
    return body + bytes([reduce(xor, body)])
