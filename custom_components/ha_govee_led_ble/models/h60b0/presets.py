"""The colours and scenes behind the lamp's button."""

from ..preset_list import no_sound
from ..separate_presets import SCENE_CODE_BYTES, SHARED_OPERATIONS, as_uploaded, separate_presets
from ..upload_terms import UploadTerms

PRESETS = separate_presets(
    colours=6,
    scenes=8,
    operations=SHARED_OPERATIONS,
    music_code_bytes=SCENE_CODE_BYTES,
    stored=as_uploaded,
    scene_sound=no_sound,
    upload=UploadTerms("status", before_write_interval=0.0),
)
