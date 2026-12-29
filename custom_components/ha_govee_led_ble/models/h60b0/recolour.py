"""Turning the hue of the H60B0's ripple scenes."""

from ...protocol.writers.recolour import Cursor, Found, Recolour, compose_into

_RIPPLE_MARKER = 0x51
_RIPPLE_HEAD = 9  # bytes of a ripple before its colour count


def _rippled(body: bytes) -> Found:
    found, cursor = Found(), Cursor(body)
    cursor.expect(_RIPPLE_MARKER)
    compose_into(found, cursor.part(cursor.word(big=True)))
    ripples = cursor.part(cursor.word(big=True))
    for _ in range(ripples.byte()):
        ripple = ripples.part(ripples.byte())
        ripple.skip(_RIPPLE_HEAD)
        for _ in range(ripple.byte()):
            ripple.colour(found)
        ripple.close()
    ripples.close()
    cursor.close()
    return found


RIPPLE_SCENE = Recolour(_rippled)
