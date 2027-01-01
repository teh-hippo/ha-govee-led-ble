"""Catalogue scenes on this lamp."""

from ...protocol.frame import parse, schema_root, serialize
from ...protocol.transport import Transfer, Upload
from ...protocol.writers.effect_bodies import Subtype
from ..catalogue import SceneOperation
from ..scenes import ALL_LAYERED_OPERATIONS, ANY_FORMAT, SceneColours, SceneRoute
from .recolour import FLAT_PALETTE, POINT_LAYERS

_WIRE = schema_root("h6022")
MatrixMarker = _WIRE.MatrixMarker


def set_speed(param: bytes, speed: int) -> bytes:
    """Apply one selected speed to every coordinate layer, keeping the catalogue prefix."""
    if not param or param[0] != MatrixMarker.catalogue_layers:
        raise ValueError("invalid matrix scene prefix")
    root = parse(_WIRE.MatrixLayersBody, param[1:], root=_WIRE())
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
        return Upload(
            Subtype.native_layers,
            bytes((MatrixMarker.upload,)) + param[1:],
            Transfer.BYTE_INDEX,
        )
    return Upload(
        Subtype.palette_diy,
        param[1:],
        Transfer.BYTE_INDEX,
    )


def scene_route(before_write_interval: float) -> SceneRoute:
    return SceneRoute(
        scene_formats=ANY_FORMAT,
        uploads=True,
        selects_every_scene=False,
        palette_colours=None,
        confirm_start=False,
        upload_reply="status",
        operations=ALL_LAYERED_OPERATIONS | {SceneOperation.NATIVE},
        native_upload=upload,
        native_speeds=set_speed,
        native_recolour={
            18: FLAT_PALETTE,
            33: FLAT_PALETTE,
            389: FLAT_PALETTE,
            390: FLAT_PALETTE,  # the reference misreads this palette; turning it is what its control offers
            464: FLAT_PALETTE,
            693: POINT_LAYERS,
        },
        recolouring=SceneColours(
            offsets=range(0, 331, 30),
            start=0,
            by_type={},
        ),
        before_write_interval=before_write_interval,
    )
