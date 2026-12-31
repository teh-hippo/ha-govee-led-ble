"""The scenes behind the projector's button."""

from dataclasses import replace

from ...protocol.frame import schema_root
from ...protocol.transport import Upload
from ..separate_presets import separate_presets
from ..upload_terms import UploadTerms
from .scenes import scene_sound

_STORED_SCENE = 5


def _stored(upload: Upload) -> Upload:
    return replace(upload, subtype=_STORED_SCENE)


PRESETS = separate_presets(
    colours=0,
    scenes=6,
    operations=schema_root("h6093").PresetOperation,
    music_code_bytes=1,
    stored=_stored,
    scene_sound=scene_sound,
    upload=UploadTerms("status", before_write_interval=0.0),
)
