"""The speaker's white noise and volume."""

from collections.abc import Mapping
from typing import Any

from ...protocol.frame import child, schema_root, serialize_frame
from ..product import Prepared, Setting
from ..vocab import NumberSpec, SelectSpec, SwitchSpec

_WIRE = schema_root("h6020")
_OFF = 0
_PLAY = 1
_SOUNDS = (
    ("sand_grains", 507),
    ("aurora", 512),
    ("bubble", 514),
    ("water_drop", 515),
    ("river", 516),
    ("beach_waves", 517),
    ("chirp", 3),
    ("bird_chirp", 2),
    ("space_journey", 503),
    ("universe", 504),
    ("raindrops_in_mountains", 506),
    ("thunderstorm", 508),
    ("spring_wind", 510),
    ("moonlight", 511),
    ("sprinkle", 5),
    ("soft_music", 6),
    ("pitter_patter", 523),
    ("halloween", 501),
    ("christmas", 502),
    ("little_train", 505),
    ("wind_bell", 509),
    ("happy_tune", 1),
    ("fireworks", 518),
    ("bonfire", 4),
)


def _command(opcode: str, body_type: str) -> tuple[Any, Any]:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(_WIRE.CommandWrite, root)
    root.body.opcode = _WIRE.CommandOp[opcode]
    root.body.body = body = child(getattr(_WIRE, body_type), root.body)
    return root, body


def _play(code: int) -> bytes:
    """Play one white noise, or stop."""
    root, body = _command("play_white_noise", "PlayWhiteNoiseCmd")
    body.state = _PLAY if code else _OFF
    if code:
        body.code = code
    body.padding = [0] * (14 if code else 16)
    return serialize_frame(root)


def _volume(level: int) -> bytes:
    root, body = _command("speaker_volume", "SpeakerVolumeCmd")
    body.level, body.padding = level, [0] * 16
    return serialize_frame(root)


def _enable(enabled: int) -> bytes:
    root, body = _command("white_noise_switch", "WhiteNoiseSwitchCmd")
    body.disabled, body.padding = int(not enabled), [0] * 16
    return serialize_frame(root)


def _choose(code: int, fresh: Mapping[Any, object]) -> Prepared | None:
    if fresh.get("phone_connected"):
        raise ValueError("Bluetooth speaker playback is active")
    if "phone_connected" not in fresh:
        return None
    return Prepared([_play(code)], {"white_noise": code})


def _set_volume(level: int, fresh: Mapping[Any, object]) -> Prepared | None:
    if fresh.get("white_noise_enabled") == 0 and not fresh.get("phone_connected"):
        raise ValueError("White noise is off and no phone is playing, so the volume cannot be changed")
    if "white_noise_enabled" not in fresh:
        return None
    return Prepared([_volume(level)], {"speaker_volume": level})


SPEAKER = (
    Setting(
        "white_noise",
        writer=_play,
        spec=SelectSpec(
            "white_noise",
            (("off", _OFF), *_SOUNDS),
            title="white_noise",
            reported_in="device_settings",
            visible_default=True,
            enabled_default=True,
        ),
        asks="device_settings",
        prepare=_choose,
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
    Setting(
        "white_noise_enabled",
        writer=_enable,
        spec=SwitchSpec("white_noise_enabled", reported_in="device_settings", visible_default=True),
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
    Setting(
        "speaker_volume",
        writer=_volume,
        spec=NumberSpec("device_settings", enabled_default=True, register="speaker_volume", bounds=(1, 100)),
        asks="device_settings",
        prepare=_set_volume,
        recover=True,
        readable=True,
        trusts_ack=False,
        ack_each=False,
        required=False,
    ),
)


def playing(player: Any) -> Mapping[Any, object]:
    return {"white_noise": player.code if player.is_playing_white_noise else _OFF}
