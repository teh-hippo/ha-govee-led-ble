"""Effects for the two sections."""

from ..effects import SectionEditor
from ..vocab import NATIVE_BODY_SUBTYPE, EffectKind, NativeEffects, NativeFamily, NativePreset, Transfer
from .sections import DualBody, Section, read

_COLOURS = ((255, 0, 0), (0, 255, 0))
_FIRST_NAME = "Night Light"
_SECOND_NAME = "Wall-washing Light"

_FIRST = (
    ("Color Temperature Breath", Section(1, parameter=100, kelvin=1700)),
    ("Fade", Section(4, palette=_COLOURS)),
    ("Breathe", Section(2, palette=_COLOURS)),
    ("Twinkle", Section(3, palette=_COLOURS)),
)

_SECOND = (
    ("Color Temperature Breath", Section(15, parameter=100, kelvin=1700)),
    ("Fade 1", Section(1, palette=_COLOURS, parameter=1)),
    ("Fade 2", Section(1, palette=_COLOURS, parameter=2)),
    ("Jumping 1", Section(2, palette=_COLOURS, parameter=1)),
    ("Jumping 2", Section(2, palette=_COLOURS, parameter=2)),
    ("Breathe 1", Section(11, palette=_COLOURS, parameter=255)),
    ("Breathe 2", Section(11, palette=_COLOURS, parameter=3, flag=1)),
    ("Marquee", Section(3, palette=_COLOURS, parameter=1)),
    ("Rainbow", Section(5, palette=_COLOURS, parameter=1)),
    ("Chasing", Section(4, palette=_COLOURS, parameter=2)),
    ("Sway", Section(6, palette=_COLOURS)),
    ("Flowing Light", Section(7, palette=_COLOURS, parameter=1, flag=1)),
    ("Hopping", Section(8, palette=_COLOURS, background=(0, 0, 0))),
    ("Stacking 1", Section(10, palette=_COLOURS, parameter=2)),
    ("Stacking 2", Section(10, palette=_COLOURS, parameter=2, flag=1)),
    ("Refresh", Section(14, palette=_COLOURS)),
)

_FAMILIES = {
    957: NativeFamily(
        EffectKind.DUAL_SECTION,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        marked=True,
        read=read,
        before_write_interval=0.0,
    )
}

_PRESETS = (
    *(
        NativePreset(n, f"{_FIRST_NAME} {name}", 957, DualBody(layer, None), template=f"0:{n}")
        for n, (name, layer) in enumerate(_FIRST)
    ),
    *(
        NativePreset(n, name, 957, DualBody(None, layer, basic=True), template=f"1:{n - 100}")
        for n, (name, layer) in enumerate(_SECOND, 100)
    ),
    NativePreset(200, f"{_FIRST_NAME} and {_SECOND_NAME}", 957, DualBody(_FIRST[0][1], _SECOND[0][1]), template="both"),
)

NATIVE = NativeEffects(
    _FAMILIES,
    _PRESETS,
    start=0,
    sections=SectionEditor(
        first=200,
        second=100,
        first_name=_FIRST_NAME,
        second_name=_SECOND_NAME,
        basic_name="Basic",
        advanced_name="Advanced",
        none_name="None",
    ),
)
