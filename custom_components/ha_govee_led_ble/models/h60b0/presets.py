"""The colours and scenes behind the lamp's button."""

from ..separate_presets import SCENE_CODE_BYTES, SHARED_OPERATIONS, as_uploaded, no_sound, separate_presets

PRESETS = separate_presets(
    colours=6,
    scenes=8,
    operations=SHARED_OPERATIONS,
    music_code_bytes=SCENE_CODE_BYTES,
    stored=as_uploaded,
    scene_sound=no_sound,
)
