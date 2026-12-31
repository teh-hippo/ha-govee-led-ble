"""The lamp's guided breathing programmes."""

from ..actions import Action
from ..breathing import Programme, ProgrammeCode, Session, exhale, hold, inhale, start_action, stop
from ..status import Read
from ..upload_terms import UploadTerms

_UPLOAD = UploadTerms("prefix_status", before_write_interval=0.0)
_SESSION = Session(minutes=5, brightness=80, keeps_light_on=True, unknown_first=10, unknown_second=1)

_AQUA = ((0, 255, 200), (255, 255, 0))
_BLUE = (0, 150, 255)
_GREEN = (0, 255, 35)
_DUSK = ((60, 0, 255), (255, 105, 0))
_YELLOW = (255, 230, 30)
_CORAL = (255, 85, 75)

BREATHING = (
    start_action(
        "start_relaxing_breathing",
        Programme(
            ProgrammeCode.relaxing, (inhale(4, *_AQUA, pause_ms=300), hold(7, _BLUE, pause_ms=300), exhale(8, _GREEN))
        ),
        _SESSION,
        minutes=(1, 60),
        brightness=(20, 100),
        then=(Read.COLOUR_MODE,),
        rearranges=False,
        button=True,
        upload=_UPLOAD,
        confirm_start=True,
    ),
    start_action(
        "start_balance_breathing",
        Programme(
            ProgrammeCode.balance,
            (
                inhale(4, *_AQUA, pause_ms=300),
                hold(4, _BLUE, pause_ms=300),
                exhale(4, _GREEN),
                hold(4, _BLUE, pause_ms=0),
            ),
        ),
        _SESSION,
        minutes=(1, 60),
        brightness=(20, 100),
        then=(Read.COLOUR_MODE,),
        rearranges=False,
        button=True,
        upload=_UPLOAD,
        confirm_start=True,
    ),
    start_action(
        "start_focus_breathing",
        Programme(
            ProgrammeCode.focus, (inhale(4, *_DUSK, pause_ms=300), hold(4, _YELLOW, pause_ms=300), exhale(6, _CORAL))
        ),
        _SESSION,
        minutes=(1, 60),
        brightness=(20, 100),
        then=(Read.COLOUR_MODE,),
        rearranges=False,
        button=True,
        upload=_UPLOAD,
        confirm_start=True,
    ),
    start_action(
        "start_quick_breathing",
        Programme(
            ProgrammeCode.quick, (inhale(3, *_DUSK, pause_ms=300), hold(3, _YELLOW, pause_ms=300), exhale(3, _CORAL))
        ),
        _SESSION,
        minutes=(1, 60),
        brightness=(20, 100),
        then=(Read.COLOUR_MODE,),
        rearranges=False,
        button=True,
        upload=_UPLOAD,
        confirm_start=True,
    ),
    Action(
        "stop_breathing",
        stop,
        then=(Read.COLOUR_MODE,),
        rearranges=False,
        button=True,
        confirm_start=False,
        upload=None,
    ),
)
