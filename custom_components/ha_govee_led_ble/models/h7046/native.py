"""Catalogue scenes that travel as the bulb string's own palettes, drawings and groups."""

from ...protocol.writers.effect_bodies import Subtype
from ..vocab import NATIVE_BODY_SUBTYPE, EffectKind, NativeEffects, NativeFamily, Transfer
from .grouped import rewrite_scene
from .palette import set_speed

LARGE_PACKET_GAP = 0.015  # seconds before each write of a large-packet upload

_FAMILIES = {
    891: NativeFamily(
        EffectKind.PALETTE,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=set_speed,
        marked=True,
        before_write_interval=0.0,
    ),
    892: NativeFamily(
        EffectKind.GROUPED,
        Transfer.WORD_INDEX,
        Subtype.grouped_effect,
        rewrite_scene=rewrite_scene,
        marked=True,
        before_write_interval=LARGE_PACKET_GAP,
    ),
    894: NativeFamily(
        EffectKind.PALETTE,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=set_speed,
        marked=True,
        before_write_interval=0.0,
    ),
    895: NativeFamily(
        EffectKind.PALETTE,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        set_speeds=set_speed,
        marked=True,
        before_write_interval=0.0,
    ),
}

NATIVE = NativeEffects(_FAMILIES, start=None, first_section=None, second_section=None)
