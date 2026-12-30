"""The bulb string's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import schema_root
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from .. import music_labels
from ..music import BY_LAMP
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    NO_COLOUR,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WIRE = schema_root("h7046")
_PRIMARY = (RED, GREEN, BLUE)

_VERTICAL = MusicParameterSpec.choice(
    _WIRE.Direction.down,
    _WIRE.Direction.up,
    _WIRE.Direction.down,
    labels={"up": "Up", "down": "Down"},
    label="Direction",
)


def _vertical(slug: str, label: str) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(_PRIMARY, {"direction": _WIRE.Direction.down}),
        palette_range=(2, 8),
        parameters={"direction": _VERTICAL},
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _switched(slug: str, label: str, setting: str, setting_label: str) -> MusicMode:
    return MusicMode(
        slug,
        _WIRE.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, {setting: 0}),
        parameters={
            setting: MusicParameterSpec(
                "switch",
                False,
                allow_none=False,
                label=setting_label,
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _write_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    """Rhythm's switch travels before the palette."""
    if code != _WIRE.ModeCode.rhythm:
        return music_body(code, palette, settings)
    return music_body(code, palette, {}, leading=settings)


_BEFORE_RHYTHM = counted_palette(
    MusicMode(
        "cover",
        _WIRE.ModeCode.cover,
        MusicPreset(_PRIMARY, {}),
        palette_range=(2, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Cover",
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    _vertical("flowing_light", music_labels.FLOWING_LIGHT),
    _switched("color_painting", music_labels.COLOR_PAINTING, "scatter", "Disperse Effect"),
    MusicMode(
        "fire",
        _WIRE.ModeCode.fire,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FIRE,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    _switched("light_waves", music_labels.LIGHT_WAVES, "sync", "Lighting Effect Sync"),
    _vertical("smudge", "Smudge"),
    upload=_write_body,
    starts=selector,
)

# Its style travels in the upload, so it stands outside counted_palette, whose start command cannot carry one.
_RHYTHM = MusicMode(
    "rhythm",
    _WIRE.ModeCode.rhythm,
    MusicPreset(MUSIC_PALETTE, {"soft": 0}),
    style_labels=("Dynamic", "Soft"),
    calm_settings={True: {"soft": 1}, False: {"soft": 0}},
    colour_modes=(),
    default_colour_mode=None,
    label=music_labels.RHYTHM,
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=True,
    upload=_write_body,
    starts=selector,
)

_AFTER_RHYTHM = counted_palette(
    MusicMode(
        "sway",
        _WIRE.ModeCode.sway,
        MusicPreset(MUSIC_PALETTE, {}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SWAY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "hopping",
        _WIRE.ModeCode.hopping,
        MusicPreset(MUSIC_PALETTE, {"background": NO_COLOUR}),
        palette_range=(4, 8),
        parameters={
            "background": MusicParameterSpec(
                "colour",
                NO_COLOUR,
                allow_none=False,
                label="Background colour",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.HOPPING,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "flow",
        _WIRE.ModeCode.flow,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.FlowDirection.forward, "groups": 2}),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.FlowDirection.forward,
                _WIRE.FlowDirection.forward,
                _WIRE.FlowDirection.reverse,
                labels={"forward": "Forward", "reverse": "Reverse"},
                label="Direction",
            ),
            "groups": MusicParameterSpec(
                "number",
                2,
                minimum=1,
                maximum=3,
                counted=True,
                allow_none=False,
                label="Number of segments",
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.FLOW,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "separation",
        _WIRE.ModeCode.separation,
        MusicPreset(MUSIC_PALETTE, {"direction": _WIRE.SeparationDirection.spread}),
        palette_range=(2, 8),
        parameters={
            "direction": MusicParameterSpec.choice(
                _WIRE.SeparationDirection.spread,
                _WIRE.SeparationDirection.left,
                _WIRE.SeparationDirection.right,
                _WIRE.SeparationDirection.spread,
                _WIRE.SeparationDirection.inward,
                labels={"left": "Left", "right": "Right", "spread": "Spread", "inward": "Inward"},
                label="Direction",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SEPARATION,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "luminous",
        _WIRE.ModeCode.luminous,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(4, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.LUMINOUS,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    upload=_write_body,
    starts=selector,
)

MUSIC = (*_BEFORE_RHYTHM, _RHYTHM, *_AFTER_RHYTHM)
