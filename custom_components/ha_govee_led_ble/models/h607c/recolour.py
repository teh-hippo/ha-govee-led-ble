"""Turning the hue of the H607C's composed scenes."""

from ...protocol.writers.recolour import Cursor, Found, Recolour, compose_into


def _composed(body: bytes) -> Found:
    found = Found()
    compose_into(found, Cursor(body))
    return found


COMPOSED_SCENE = Recolour(_composed)
