"""Catalogue scenes on this lamp."""

from ...protocol.frame import schema_root
from ...protocol.transport import Upload
from ...protocol.writers.effect_bodies import Subtype
from ..catalogue import SceneOperation
from ..scenes import RGB_SCENE_OPERATIONS, SceneRoute

CurtainMarker = schema_root("h70b1").CurtainMarker


def upload(param: bytes) -> Upload:
    """Replace the catalogue marker with the single-panel upload subtype."""
    if not param[1:]:
        raise ValueError("empty curtain scene")
    marker = CurtainMarker(param[0])
    subtype = Subtype.curtain_picture if marker is CurtainMarker.picture else Subtype.curtain_animation
    return Upload(subtype, param[1:])


SCENES = SceneRoute(operations=RGB_SCENE_OPERATIONS | {SceneOperation.NATIVE}, native_upload=upload)
