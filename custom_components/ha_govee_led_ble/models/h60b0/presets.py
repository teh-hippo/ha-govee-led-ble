"""The whites and scenes behind the lamp's button."""

from dataclasses import replace

from ..editing import RefusedValueError
from ..lamp_presets import LampPreset, PresetValue
from ..preset_list import no_sound
from ..separate_presets import SCENE_CODE_BYTES, SHARED_OPERATIONS, as_uploaded, separate_presets
from ..upload_terms import UploadTerms

_LISTS = separate_presets(
    colours=8,
    scenes=6,
    operations=SHARED_OPERATIONS,
    music_code_bytes=SCENE_CODE_BYTES,
    stored=as_uploaded,
    scene_sound=no_sound,
    upload=UploadTerms("status", before_write_interval=0.0),
)


def _add(current: tuple[LampPreset, ...], value: PresetValue) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    if isinstance(value, tuple):
        raise RefusedValueError("The lamp's button keeps only white temperatures, not colours")
    return _LISTS.add(current, value)


PRESETS = replace(_LISTS, add=_add)
