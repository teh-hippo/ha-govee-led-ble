"""The lamp's guided breathing programmes."""

from ..actions import Action
from ..breathing import Programme, ProgrammeCode, Session, exhale, hold, inhale, start_action, stop
from ..status import Read
from ..upload_terms import UploadTerms

_UPLOAD = UploadTerms("prefix_status", before_write_interval=0.0)
_SESSION = Session(minutes=5, brightness=80, keeps_light_on=True, unknown_first=10, unknown_second=1)

_WARM = ((250, 240, 150), (255, 170, 0))
_BLUE = (28, 155, 255)
_GREEN = (20, 255, 178)
_DUSK = ((100, 20, 255), (255, 60, 0))
_AMBER = (255, 180, 10)
_PINK = (255, 130, 155)

BREATHING = (
    start_action(
        "start_relaxing_breathing",
        Programme(
            ProgrammeCode.relaxing, (inhale(4, *_WARM, pause_ms=300), hold(7, _BLUE, pause_ms=300), exhale(8, _GREEN))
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
                inhale(4, *_WARM, pause_ms=300),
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
            ProgrammeCode.focus, (inhale(4, *_DUSK, pause_ms=300), hold(4, _AMBER, pause_ms=300), exhale(6, _PINK))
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
            ProgrammeCode.quick, (inhale(3, *_DUSK, pause_ms=300), hold(3, _AMBER, pause_ms=300), exhale(3, _PINK))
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
