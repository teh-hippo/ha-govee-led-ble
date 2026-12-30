"""The table lamp's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import SharedValues, child, rgb_node, schema_root, serialize
from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import selector
from ...protocol.writers.effect_bodies import Subtype
from .. import music_labels
from ..music import BY_LAMP
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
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

_Wire = schema_root("h6020")
_CODE = _Wire.MusicMode

_BLOOM_BASE = (255, 235, 36)
_BRIGHTNESS = MusicParameterSpec(
    "number",
    20,
    minimum=5,
    maximum=30,
    counted=False,
    allow_none=False,
    label="Relative brightness",
)
_RISING = _Wire.MusicVertical.up
_UPWARD = _Wire.MusicSpread.up
_CLOCKWISE = _Wire.MusicRotation.clockwise

_TAILS = {
    _CODE.separation: _Wire.MusicSeparation,
    _CODE.sky: _Wire.MusicSky,
    _CODE.color_painting: _Wire.MusicPainting,
    _CODE.dandelion: _Wire.MusicDandelion,
    _CODE.windmill: _Wire.MusicWindmill,
    **dict.fromkeys((_CODE.rhythm, _CODE.beat_a, _CODE.beat_b), _Wire.MusicStyle),
    **dict.fromkeys(
        (_CODE.hopping, _CODE.bloom, _CODE.gridding, _CODE.ripple, _CODE.meteor_shower, _CODE.drifting),
        _Wire.MusicBackground,
    ),
}


def _write_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    root = _Wire.MusicBody()
    root.mode, root.num_palette = code, len(palette)
    root.palette = [rgb_node(root, colour) for colour in palette]
    colours = len(palette)
    if settings:
        root.tail = child(_TAILS[_CODE(code)], root)
        for name, value in settings.items():
            setattr(root.tail, name, rgb_node(root.tail, value) if isinstance(value, tuple) else value)
            colours += isinstance(value, tuple)
    plain = sum(not isinstance(value, tuple) for value in settings.values())
    size = 2 + colours * SharedValues().rgb_size + plain
    return fragment_byte_indexed(Subtype.music_body, serialize(root, size))


def _mode(
    slug: str,
    label: str,
    minimum_colours: int = 1,
    *,
    palette: tuple[Rgb, ...] = MUSIC_PALETTE,
    parameters: Mapping[str, MusicParameterSpec] | None = None,
    **settings: int | Rgb,
) -> MusicMode:
    return MusicMode(
        slug,
        _CODE[slug],
        MusicPreset(palette, settings),
        parameters=parameters or {},
        palette_range=(minimum_colours, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=label,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    )


def _base(colour: Rgb) -> dict[str, MusicParameterSpec]:
    return {
        "base_colour": MusicParameterSpec(
            "colour",
            colour,
            allow_none=False,
            label="Background colour",
        ),
        "relative_brightness": _BRIGHTNESS,
    }


def _background(slug: str, label: str, minimum_colours: int = 1, base: Rgb = BLUE) -> MusicMode:
    return _mode(slug, label, minimum_colours, parameters=_base(base), base_colour=base, relative_brightness=20)


_DANDELION = {
    "direction": MusicParameterSpec.choice(
        _RISING,
        _Wire.MusicVertical.up,
        _Wire.MusicVertical.down,
        labels={"up": "Up", "down": "Down"},
        label="Direction",
    ),
    "colourful_effect": MusicParameterSpec(
        "switch",
        True,
        allow_none=False,
        label="Colourful",
    ),
}

_FIRST_TAB_BEFORE_RHYTHM = (
    _background("ripple", "Ripple"),
    _mode(
        "separation",
        music_labels.SEPARATION,
        2,
        parameters={
            "gradient": MusicParameterSpec(
                "switch",
                False,
                allow_none=False,
                label="Quake Effect",
            ),
            "direction": MusicParameterSpec.choice(
                _UPWARD,
                _Wire.MusicSpread.up,
                _Wire.MusicSpread.spread,
                _Wire.MusicSpread.down,
                labels={"up": "Up", "spread": "Spread", "down": "Down"},
                label="Direction",
            ),
        },
        gradient=0,
        direction=_UPWARD,
        reserved=0,
        speed=99,
    ),
    _mode("flexing", music_labels.FLEXING, 2),
    _mode("kaleidoscope", "Kaleidoscope", 2),
    _mode("energetic", music_labels.ENERGIC),
)
_FIRST_TAB_AFTER_RHYTHM = (
    _background("gridding", "Gridding", 2),
    _mode(
        "windmill",
        music_labels.WINDMILL,
        3,
        parameters={
            "direction": MusicParameterSpec.choice(
                _CLOCKWISE,
                _Wire.MusicRotation.clockwise,
                _Wire.MusicRotation.counterclockwise,
                labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise"},
                label="Direction",
            )
        },
        direction=_CLOCKWISE,
    ),
)
_SECOND_TAB = (
    _mode("fire", music_labels.FIRE),
    _mode(
        "sky",
        "Sky",
        palette=(GREEN,),
        parameters={
            "base_colour": MusicParameterSpec(
                "colour",
                BLUE,
                allow_none=False,
                label="Background colour",
            )
        },
        base_colour=BLUE,
    ),
    _mode(
        "color_painting",
        music_labels.COLOR_PAINTING,
        parameters=_base(BLUE),
        reserved=0,
        base_colour=BLUE,
        relative_brightness=20,
    ),
    _background("bloom", music_labels.BLOOM, base=_BLOOM_BASE),
    _background("meteor_shower", music_labels.METEOR_SHOWER),
    _background("hopping", music_labels.HOPPING),
    _background("drifting", "Drifting", 3),
)

MUSIC_BELOW_1_00_25 = counted_palette(
    *_FIRST_TAB_BEFORE_RHYTHM,
    _mode("rhythm", music_labels.RHYTHM, style=1),
    *_FIRST_TAB_AFTER_RHYTHM,
    *_SECOND_TAB,
    _mode(
        "dandelion",
        music_labels.DANDELION,
        2,
        parameters=_DANDELION,
        direction=_RISING,
        colourful_effect=1,
    ),
    upload=_write_body,
    starts=selector,
)
MUSIC = counted_palette(
    *_FIRST_TAB_BEFORE_RHYTHM,
    _mode("beat_a", "Beat A", style=0),
    *_FIRST_TAB_AFTER_RHYTHM,
    *_SECOND_TAB,
    _mode(
        "dandelion",
        music_labels.DANDELION,
        2,
        parameters={**_DANDELION, **_base(BLUE)},
        direction=_RISING,
        colourful_effect=1,
        base_colour=BLUE,
        relative_brightness=20,
    ),
    _mode("beat_b", "Beat B", style=1),
    upload=_write_body,
    starts=selector,
)
