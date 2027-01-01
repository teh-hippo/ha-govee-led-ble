"""The sound wave and clap games, and the result the lamp reports when a clap round ends."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers import standard_queries
from ..own_protocol import OwnProtocol, OwnSetting
from ..vocab import ACK, SensorSpec

if TYPE_CHECKING:
    from ..product import Resolved

_GAMES = ("sound_wave", "clap")
_DISPLAYS = ("cycle", "action")
_DIFFICULTIES = ("low", "medium", "high")
_LEVELS = 7
_SENSITIVITY_MAX = 99
_INTERVALS = (14, 28, 42, 56, 70, 98, 126)
_ROUND_MS = 300_000
_UNSET = 0xFF
_DEFAULTS = {"sensitivity": 50, "level": 2, "display": "cycle", "difficulty": "low"}
_LOST, _WON = 0, 2
_WON_RESULT, _LOST_RESULT = "won", "lost"


def _wire() -> Any:
    return schema_root("h70c2")


def _frame(game: Any) -> bytes:
    wire = _wire()
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = wire.CommandOp.multi
    root.body.body = multi = child(wire.SegmentedMulti, root.body)
    multi.sub = wire.MultiSub.game
    multi.sub_body = command = child(wire.GameCmd, multi)
    game(wire, command)
    return serialize_frame(root)


def _whole(value: object, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"game setting must be between {low} and {high}")
    return value


def _settings(chosen: Mapping[str, Any]) -> tuple[str, int, int, int | None]:
    values = {**_DEFAULTS, **{name: value for name, value in chosen.items() if value is not None}}
    if values.keys() - {"game", *_DEFAULTS}:
        raise ValueError("unknown game setting")
    game, display = values.get("game"), values["display"]
    if game not in _GAMES or display not in _DISPLAYS or values["difficulty"] not in _DIFFICULTIES:
        raise ValueError("unknown game setting")
    sensitivity = _whole(values["sensitivity"], 0, _SENSITIVITY_MAX)
    if game == "sound_wave":
        return game, sensitivity, _whole(values["level"], 1, _LEVELS), None
    action = display == "action"
    return game, sensitivity, _DISPLAYS.index(display), _DIFFICULTIES.index(values["difficulty"]) if action else 0


def _set(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    game, sensitivity, setting, difficulty = _settings(values)

    def settings(wire: Any, command: Any) -> None:
        command.write = wire.GameWrite.settings
        command.body = body = child(wire.GameSettings, command)
        body.sensitivity, body.game = sensitivity, wire.Game[game]
        if difficulty is None:
            body.details = details = child(wire.SoundWaveSettings, body)
            details.level, details.interval = setting, _INTERVALS[setting - 1]
        else:
            body.details = details = child(wire.ClapSettings, body)
            details.display, details.difficulty = wire.GameDisplay(setting), difficulty
        body.zeros = [0] * (15 - 2 - (3 if difficulty is None else 2))

    return [_frame(settings)]


def _round(status: str) -> bytes:
    def round_(wire: Any, command: Any) -> None:
        command.write = wire.GameWrite.round
        command.body = body = child(wire.GameRound, command)
        body.status = wire.GameRoundStatus[status]
        if status == "start":
            body.seconds = _ROUND_MS // 1000
        body.zeros = [0] * (12 if status == "start" else 14)

    return _frame(round_)


def _set_round(_m: Resolved, values: Mapping[str, Any]) -> list[bytes]:
    if dict(values) not in ({"status": "start"}, {"status": "stop"}):
        raise ValueError("unknown game setting")
    return [_round(values["status"])]


def _attributes(game: str, sensitivity: int, setting: int, difficulty: int, remaining_ms: int) -> dict[str, object]:
    if game == "sound_wave":
        return {"sensitivity": sensitivity, "level": setting}
    if setting != 1:
        return {"sensitivity": sensitivity, "display": "cycle"}
    return {
        "sensitivity": sensitivity,
        "display": "action",
        "difficulty": _DIFFICULTIES[difficulty] if difficulty < len(_DIFFICULTIES) else difficulty,
        "remaining_seconds": remaining_ms // 1000,
    }


def _value(game: str, attributes: Mapping[str, object]) -> tuple[str, tuple[tuple[str, object], ...]]:
    return game, tuple(attributes.items())


def _reported(_m: Resolved, data: Any) -> Mapping[Any, object]:
    if getattr(data.mode, "name", None) != "game":
        return {}
    body = data.mode_body
    elapsed = body.elapsed_ms
    unset = elapsed == 0 or elapsed & 0xFF == _UNSET or elapsed > _ROUND_MS
    remaining = 0 if unset else _ROUND_MS - elapsed
    game = "clap" if body.game == 1 else "sound_wave"
    return {"game": _value(game, _attributes(game, body.sensitivity, body.setting, body.difficulty, remaining))}


def _shows(_m: Resolved, values: Mapping[str, Any]) -> Mapping[Any, object]:
    game, sensitivity, setting, difficulty = _settings(values)
    shown = _attributes(game, sensitivity, setting, difficulty or 0, 0)
    return {"game": _value(game, shown), "mode": ("game", None)}


def _result(_m: Resolved, data: Any) -> Mapping[Any, object]:
    if data.status == _LOST:
        return {"game_result": (_LOST_RESULT, ())}
    if data.status != _WON:
        return {"game_result": None}
    return {"game_result": (_WON_RESULT, (("seconds", round(data.elapsed_ms / 1000, 1)),))}


def _state(value: object) -> str | None:
    return value[0] if isinstance(value, tuple) else None


def _details(value: object) -> Mapping[str, object] | None:
    return dict(value[1]) if isinstance(value, tuple) else None


OWN = OwnProtocol(
    settings={
        "game": OwnSetting(
            _set,
            _shows,
            spec=SensorSpec("game", _GAMES, state=_state, attributes=_details, enabled_default=True),
            confirm=ACK,
        ),
        "game_round": OwnSetting(
            _set_round,
            lambda _m, _values: {},
            confirm=ACK,
        ),
    },
    sensors={
        "game_result": SensorSpec(
            "game_result", (_WON_RESULT, _LOST_RESULT), state=_state, attributes=_details, enabled_default=True
        )
    },
    queries=dict.fromkeys(("game", "game_result"), standard_queries.colour_mode),
    replies={"colour_mode": _reported, "game_result": _result},
)
