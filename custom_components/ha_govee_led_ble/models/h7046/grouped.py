"""Catalogue scenes made of bulb groups."""

from ...protocol.frame import parse_exact
from ...protocol.writers.effect_bodies import GroupedEffect, grouped_body

BULBS = 10


def rewrite_scene(body: bytes) -> bytes:
    """A scene's groups as the editor writes them: identical effects share one mask."""
    assignments = []
    for group in parse_exact(GroupedEffect, body).groups:
        mask = int.from_bytes(group.mask, "little")
        assignments.append(([bulb + 1 for bulb in range(mask.bit_length()) if mask >> bulb & 1], group.effect))
    return grouped_body(BULBS, assignments)
