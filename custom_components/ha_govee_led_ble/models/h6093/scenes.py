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
    8647: "song_of_insects",
    8648: "happy_tune",
    8651: "bird_chirp",
    8653: "river",
    8654: "wind_chime",
    8655: "surge",
    8656: "bonfire",
    8657: "drizzle",
    8659: "raindrops_in_mountains",
    8661: "song_of_insects",
    8662: "lullaby",
    8664: "starry_sky",
    8665: "lullaby",
    8666: "deep_sea",
    8702: "starry_sky",
    8703: "starry_sky",
    8704: "starry_sky",
    8705: "quiet",
    8707: "happy_tune",
    8708: "wind",
    8710: "happy_tune",
    8711: "happy_tune",
    8712: "raindrops_in_mountains",
    8713: "breeze",
    8714: "quiet",
    8715: "raindrops_in_mountains",
    8716: "starry_sky",
    8717: "music_box",
    8719: "music_box",
    8720: "music_box",
}


def scene_sound(code: int) -> int:
    return track_code(_SOUNDS[code]) if code in _SOUNDS else _SILENT


def start_scene(code: int) -> bytes:
    command = _WIRE.Command()
    command.opcode = _WIRE.CommandOp.multi
    multi = command.body = child(_WIRE.Multi, command)
    multi.sub = _WIRE.Mode.scene
    body = multi.sub_body = child(_WIRE.SceneWithMusic, multi)
    body.code, body.music_code, body.unknown_tail = code, scene_sound(code), bytes(_TAIL)
    return serialize_frame(command)


def scene_route(before_write_interval: float) -> SceneRoute:
    return SceneRoute(
        scene_formats=frozenset(),
        uploads=True,
        selects_every_scene=False,
        operations=frozenset({SceneOperation.PLAIN, SceneOperation.NATIVE}),
        native_upload=scene,
        native_speeds=speeds,
        palette_colours=None,
        confirm_start=True,
        upload_reply="status",
        before_write_interval=before_write_interval,
    )
