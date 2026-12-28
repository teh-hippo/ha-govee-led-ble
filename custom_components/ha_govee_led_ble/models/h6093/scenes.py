"""How H6093 scenes are sent, and the lamp sound each one starts with."""

from ...protocol.frame import child, schema_root, serialize_frame
from ..catalogue import SceneOperation
from ..scenes import SceneRoute
from .projector import scene, speeds
from .sounds import track_code

_WIRE = schema_root("h6093")
_SILENT = 0
_TAIL = 12  # zero bytes after the sound, up to the checksum
_SOUNDS = {
    8647: "summer_insects",
    8648: "upbeat",
    8651: "bird_calls",
    8653: "running_water",
    8654: "woodland_birds",
    8655: "ocean_surf",
    8656: "fire",
    8657: "light_rain",
    8659: "rain_drops",
    8661: "summer_insects",
    8662: "lullaby",
    8664: "night_sky",
    8665: "lullaby",
    8666: "deep_water",
    8702: "night_sky",
    8703: "night_sky",
    8704: "night_sky",
    8705: "calm",
    8707: "upbeat",
    8708: "wind",
    8710: "upbeat",
    8711: "upbeat",
    8712: "rain_drops",
    8713: "waterside_breeze",
    8714: "calm",
    8715: "rain_drops",
    8716: "night_sky",
    8717: "night_music",
    8719: "night_music",
    8720: "night_music",
}


def _start(code: int) -> bytes:
    sound = _SOUNDS.get(code)
    command = _WIRE.Command()
    command.opcode = _WIRE.CommandOp.multi
    multi = command.body = child(_WIRE.Multi, command)
    multi.sub = _WIRE.Mode.scene
    body = multi.sub_body = child(_WIRE.SceneWithMusic, multi)
    body.code, body.music_code, body.unknown_tail = code, track_code(sound) if sound else _SILENT, bytes(_TAIL)
    return serialize_frame(command)


SCENES = SceneRoute(
    operations=frozenset({SceneOperation.PLAIN, SceneOperation.NATIVE}),
    native_upload=scene,
    native_speeds=speeds,
    start=_start,
    confirm_start=True,
)
