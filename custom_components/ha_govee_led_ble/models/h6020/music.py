"""The table lamp's music modes."""

from collections.abc import Mapping, Sequence

from ...protocol.converters import Rgb
from ...protocol.frame import SharedValues, child, rgb_node, schema_root, serialize
from ...protocol.transport import fragment_byte_indexed
from ...protocol.writers.effect_bodies import Subtype
from ..vocab import BLUE, GREEN, MUSIC_PALETTE, MUSIC_PALETTE_MAX, Music, MusicMode, MusicParameterSpec, MusicPreset

_Wire = schema_root("h6020")
_CODE = _Wire.MusicMode

_BLOOM_BASE = (255, 235, 36)
_BRIGHTNESS = MusicParameterSpec("number", 20, minimum=5, maximum=30)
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
        palette_range=(minimum_colours, MUSIC_PALETTE_MAX),
    )


def _base(colour: Rgb) -> dict[str, MusicParameterSpec]:
    return {"base_colour": MusicParameterSpec("colour", colour), "relative_brightness": _BRIGHTNESS}


def _background(slug: str, minimum_colours: int = 1, base: Rgb = BLUE) -> MusicMode:
    return _mode(slug, minimum_colours, parameters=_base(base), base_colour=base, relative_brightness=20)


_DANDELION = {
    "direction": MusicParameterSpec.choice(_RISING),
    "colourful_effect": MusicParameterSpec("switch", True),
}

_SHARED = (
    _mode("energetic"),
    _mode("fire"),
    _mode(
        "separation",
        2,
        parameters={"gradient": MusicParameterSpec("switch", False), "direction": MusicParameterSpec.choice(_UPWARD)},
        gradient=0,
        direction=_UPWARD,
        reserved=0,
        speed=99,
    ),
    _background("hopping"),
    _background("bloom", base=_BLOOM_BASE),
    _background("gridding", 2),
    _background("ripple"),
    _mode("kaleidoscope", 2),
    _background("meteor_shower"),
    _mode("flexing", 2),
    _mode("sky", palette=(GREEN,), parameters={"base_colour": MusicParameterSpec("colour", BLUE)}, base_colour=BLUE),
    _mode("color_painting", parameters=_base(BLUE), reserved=0, base_colour=BLUE, relative_brightness=20),
    _background("drifting", 3),
    _mode("windmill", 3, parameters={"direction": MusicParameterSpec.choice(_CLOCKWISE)}, direction=_CLOCKWISE),
)

EARLY_MUSIC = Music(
    body_format="counted_palette",
    write_body=_write_body,
    modes=(
        *_SHARED,
        _mode("dandelion", 2, parameters=_DANDELION, direction=_RISING, colourful_effect=1),
        _mode("rhythm", style=1),
    ),
)
MUSIC = Music(
    body_format="counted_palette",
    write_body=_write_body,
    modes=(
        *_SHARED,
        _mode(
            "dandelion",
            2,
            parameters={**_DANDELION, **_base(BLUE)},
            direction=_RISING,
            colourful_effect=1,
            base_colour=BLUE,
            relative_brightness=20,
        ),
        _mode("beat_a", style=0),
        _mode("beat_b", style=1),
    ),
)
