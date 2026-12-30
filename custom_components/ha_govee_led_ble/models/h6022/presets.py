"""The colours and scenes behind the lamp's button."""

from dataclasses import replace

from ...protocol.transport import Upload
from ...protocol.writers.effect_bodies import Subtype
from ..preset_list import no_sound
from ..separate_presets import SCENE_CODE_BYTES, SHARED_OPERATIONS, separate_presets
from ..upload_terms import UploadTerms

_STORED_LAYERS = 5


def _stored(upload: Upload) -> Upload:
    """A stored drawing scene has its own type in place of the marker that starts its upload."""
    if upload.subtype != Subtype.native_layers:
        return upload
    return replace(upload, subtype=_STORED_LAYERS, body=upload.body[1:])


PRESETS = separate_presets(
    colours=6,
    scenes=8,
    operations=SHARED_OPERATIONS,
    music_code_bytes=SCENE_CODE_BYTES,
    stored=_stored,
    scene_sound=no_sound,
    upload=UploadTerms("status", before_write_interval=0.0),
)
