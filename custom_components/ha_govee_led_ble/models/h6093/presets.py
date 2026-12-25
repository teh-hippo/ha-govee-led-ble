"""The scenes behind the projector's button."""

from dataclasses import replace

from ...protocol.frame import schema_root
from ...protocol.transport import Upload
from ..separate_presets import separate_presets

_STORED_SCENE = 5


def _stored(upload: Upload) -> Upload:
    return replace(upload, subtype=_STORED_SCENE)


PRESETS = separate_presets(
    scenes=8, operations=schema_root("h6093").PresetOperation, one_byte_music=True, stored=_stored
)
