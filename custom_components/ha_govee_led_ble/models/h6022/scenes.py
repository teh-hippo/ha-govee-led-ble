"""Catalogue scenes on this lamp."""

from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers.effect_bodies import MatrixMarker, Subtype
from ..catalogue import SceneOperation
from ..scenes import ALL_LAYERED_OPERATIONS, SceneRoute


def upload(param: bytes) -> list[bytes]:
    """Translate the catalogue discriminator before splitting the upload into frames."""
    if not param:
        raise ValueError("matrix scene has no catalogue prefix")
    if param[0] in (MatrixMarker.catalogue_motion, MatrixMarker.catalogue_layers):
        return fragment_byte_indexed(Subtype.native_layers, bytes((MatrixMarker.upload,)) + param[1:])
    return fragment_byte_indexed(Subtype.palette_diy, param[1:])


SCENES = SceneRoute(operations=ALL_LAYERED_OPERATIONS | {SceneOperation.NATIVE}, native_upload=upload)
