"""The lamp's guided breathing programmes."""

from ..breathing import STOP, Programme, ProgrammeCode, Session, exhale, hold, inhale, start_action

_SESSION = Session(minutes=5, brightness=80, keeps_light_on=True)

_AQUA = ((0, 255, 200), (255, 255, 0))
_BLUE = (0, 150, 255)
_GREEN = (0, 255, 35)
_DUSK = ((60, 0, 255), (255, 105, 0))
_YELLOW = (255, 230, 30)
_CORAL = (255, 85, 75)

BREATHING = (
    start_action(
        "start_relaxing_breathing",
        Programme(ProgrammeCode.relaxing, (inhale(4, *_AQUA), hold(7, _BLUE), exhale(8, _GREEN))),
        _SESSION,
    ),
    start_action(
        "start_balance_breathing",
        Programme(
            ProgrammeCode.balance,
            (inhale(4, *_AQUA), hold(4, _BLUE), exhale(4, _GREEN), hold(4, _BLUE, pause_ms=0)),
        ),
        _SESSION,
    ),
    start_action(
        "start_focus_breathing",
        Programme(ProgrammeCode.focus, (inhale(4, *_DUSK), hold(4, _YELLOW), exhale(6, _CORAL))),
        _SESSION,
    ),
    start_action(
        "start_quick_breathing",
        Programme(ProgrammeCode.quick, (inhale(3, *_DUSK), hold(3, _YELLOW), exhale(3, _CORAL))),
        _SESSION,
    ),
    STOP,
)
