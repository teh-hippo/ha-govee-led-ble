"""Catalogue scenes on this lamp."""

from ...protocol.frame import parse, schema_root, serialize
from ...protocol.transport import Upload
from ...protocol.writers.effect_bodies import Subtype
from ..catalogue import SceneOperation
from ..scenes import ALL_LAYERED_OPERATIONS, SceneRoute

_Matrix = schema_root("matrix_layers")
MatrixMarker = _Matrix.Marker


def set_speed(param: bytes, speed: int) -> bytes:
    """Apply one selected speed to every coordinate layer, keeping the catalogue prefix."""
    if not param or param[0] != MatrixMarker.catalogue_layers:
        raise ValueError("invalid matrix scene prefix")
    root = parse(_Matrix, param[1:])
    if root._io.pos() != len(param) - 1:
        raise ValueError("trailing matrix scene data")
    for layer in root.layers:
        layer.body.speed = speed
    return param[:1] + serialize(root, len(param) - 1)


def upload(param: bytes) -> Upload:
    """Translate the catalogue discriminator before splitting the upload into frames."""
    if not param:
        raise ValueError("matrix scene has no catalogue prefix")
    if param[0] in (MatrixMarker.catalogue_motion, MatrixMarker.catalogue_layers):
        return Upload(Subtype.native_layers, bytes((MatrixMarker.upload,)) + param[1:])
    return Upload(Subtype.palette_diy, param[1:])


SCENES = SceneRoute(
    operations=ALL_LAYERED_OPERATIONS | {SceneOperation.NATIVE}, native_upload=upload, native_speeds=set_speed
)
