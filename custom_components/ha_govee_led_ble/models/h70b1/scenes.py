"""Catalogue scenes on this lamp."""

from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers.effect_bodies import EffectBodies, Subtype
from ..catalogue import SceneOperation
from ..scenes import RGB_SCENE_OPERATIONS, SceneRoute

CurtainMarker = EffectBodies.CurtainMarker


def upload(param: bytes) -> list[bytes]:
    """Replace the catalogue marker with the single-panel upload subtype."""
    if not param[1:]:
        raise ValueError("empty curtain scene")
    marker = CurtainMarker(param[0])
    subtype = Subtype.curtain_picture if marker is CurtainMarker.picture else Subtype.curtain_animation
    return fragment_byte_indexed(subtype, param[1:])


SCENES = SceneRoute(operations=RGB_SCENE_OPERATIONS | {SceneOperation.NATIVE}, native_upload=upload)
