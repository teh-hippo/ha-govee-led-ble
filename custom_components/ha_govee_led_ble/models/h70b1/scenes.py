"""Catalogue scenes on this lamp."""

from ...protocol.frame import schema_root
from ...protocol.transport import Transfer, Upload
from ...protocol.writers.effect_bodies import Subtype
from ..catalogue import SceneOperation
from ..scenes import RGB_SCENE_OPERATIONS, SceneColours, SceneRoute
from .recolour import PAIRED_EFFECT, PICTURE_LAYERS

CurtainMarker = schema_root("h70b1").CurtainMarker


def upload(param: bytes) -> Upload:
    """A scene names its single-panel kind where the catalogue has its marker, unlike a drawing."""
    if not param[1:]:
        raise ValueError("empty curtain scene")
    marker = CurtainMarker(param[0])
    kind = Subtype.curtain_picture if marker is CurtainMarker.picture else Subtype.curtain_animation
    return Upload(
        Subtype.curtain_scene,
        bytes((kind,)) + param[1:],
        Transfer.BYTE_INDEX,
    )


SCENES = SceneRoute(
    scene_formats=frozenset(),
    uploads=True,
    selects_every_scene=False,
    palette_colours=None,
    confirm_start=False,
    upload_reply="status",
    operations=RGB_SCENE_OPERATIONS | {SceneOperation.NATIVE},
    native_upload=upload,
    native_recolour={
        467: PICTURE_LAYERS,
        533: PAIRED_EFFECT,
        534: PAIRED_EFFECT,
        535: PAIRED_EFFECT,
        541: PAIRED_EFFECT,
        542: PAIRED_EFFECT,
        552: PAIRED_EFFECT,
        553: PAIRED_EFFECT,
        555: PAIRED_EFFECT,
        556: PAIRED_EFFECT,
    },
    recolouring=SceneColours(
        offsets=range(0, 331, 30),
        start=0,
        by_type={},
    ),
    before_write_interval=0.0,
)
