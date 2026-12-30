"""The projector's own sounds: which one plays, whether it plays, and how loud."""

from collections.abc import Mapping
from typing import Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..product import Prepared, Setting
from ..status import Read
from ..vocab import NumberSpec, SelectSpec, SwitchSpec
from .projector import setting

_WIRE = schema_root("h6093")
_ENABLE = 6
_NO_TRACK = (0, 0xFF)
_FIRST = 1
_TRACKS = (
    "deep_sea",
    "starry_sky",
    "lullaby",
    "wind_chime",
    "song_of_insects",
    "drizzle",
    "river",
    "surge",
    "bonfire",
    "raindrops_in_mountains",
    "bird_chirp",
    "breeze",
    "wind",
    "quiet",
    "happy_tune",
    "music_box",
    "clock",
    "little_train",
)


def track_code(name: str) -> int:
    return _TRACKS.index(name) + _FIRST


def _play(track: int, playing: int = 1) -> bytes:
    command = _WIRE.Command()
    command.opcode = _WIRE.CommandOp.playback
    command.body = child(_WIRE.Playback, command)
    command.body.track, command.body.playing = track, playing
    command.body.padding = [0] * 15
    return serialize_frame(command)


def _volume(level: int) -> bytes:
    command = _WIRE.Command()
    command.opcode = _WIRE.CommandOp.volume
    command.body = child(_WIRE.Volume, command)
    command.body.level, command.body.padding = level, [0] * 16
    return serialize_frame(command)


def _enable(enabled: int) -> list[bytes]:
    return [setting(_ENABLE, enabled), *([_play(_FIRST)] if enabled else [])]


def _playing(track: int) -> dict[str, object]:
    return {"local_sound": track, "local_sound_playback": 1, "local_sound_enabled": 1}


def _speaker_known(fresh: Mapping[Any, object]) -> bool:
    if fresh.get("bluetooth_speaker"):
        raise ValueError("Bluetooth speaker playback is active")
    return "bluetooth_speaker" in fresh


def _choose(track: int, fresh: Mapping[Any, object]) -> Prepared | None:
    return Prepared([_play(track)], _playing(track)) if _speaker_known(fresh) else None


def _pause_or_resume(playing: int, fresh: Mapping[Any, object]) -> Prepared | None:
    track = fresh.get("local_sound")
    if (playing and not _speaker_known(fresh)) or type(track) is not int or track in _NO_TRACK:
        return None
    return Prepared([_play(track, playing)], _playing(track) if playing else {"local_sound": track})


SOUNDS = (
    Setting(
        "local_sound",
        writer=_play,
        spec=SelectSpec(
            "local_sound",
            tuple((name, code) for code, name in enumerate(_TRACKS, _FIRST)),
            title="local_sound",
            reported_in=Read.PARTS,
            visible_default=True,
            enabled_default=True,
        ),
        shows=_playing,
        asks=Read.PARTS,
        prepare=_choose,
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
    Setting(
        "local_sound_enabled",
        writer=_enable,
        spec=SwitchSpec("local_sound_enabled", reported_in=Read.PARTS, visible_default=True),
        shows=lambda enabled: _playing(_FIRST) if enabled else {},
        ack_each=True,
        recover=True,
        readable=True,
        trusts_ack=False,
        required=False,
    ),
    Setting(
        "local_sound_playback",
        spec=SwitchSpec("local_sound_playback", reported_in=Read.PARTS, visible_default=True),
        asks=Read.PARTS,
        prepare=_pause_or_resume,
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
    Setting(
        "local_volume",
        writer=_volume,
        spec=NumberSpec(Read.PARTS, enabled_default=True, register="local_volume", bounds=(1, PERCENT_MAX)),
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
)
