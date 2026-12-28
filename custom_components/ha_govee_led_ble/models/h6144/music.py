"""Music on protocols 1/1 and 1/2, whose Energetic mode carries no colour flag."""

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, schema_root, serialize_frame
from ...protocol.writers.masked_music import Music as MaskedMusic
from .. import music_labels
from ..vocab import (
    LONG_STRIP_LIGHTS,
    MUSIC_PALETTE,
    MusicCode,
    MusicMode,
    MusicPreset,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    sensitivity_alone,
    separation,
)

STANDARD_MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
    ),
)
MASKED_MUSIC = (
    MusicMode(
        "energetic",
        MaskedMusic.MusicMode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.ENERGIC,
    ),
    MusicMode(
        "rhythm",
        MaskedMusic.MusicMode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
    ),
    MusicMode(
        "spectrum",
        MaskedMusic.MusicMode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.SPECTRUM,
    ),
    MusicMode(
        "rolling",
        MaskedMusic.MusicMode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label=music_labels.ROLLING,
    ),
)

_WIRE = schema_root("h6144")
_CODES = schema_root("masked_music").MusicMode
_SELECTOR = 0x11
_BODY_BYTES = 16


def short_energetic_selector(mode_id: int, sensitivity: int, *, calm: bool = False, colour: Rgb | None = None) -> bytes:
    root = _WIRE.Write()
    root.header = schema_root("framing").Prefix.command
    command = root.body = child(_WIRE.CommandWrite, root)
    command.opcode = _WIRE.CommandOp.multi
    multi = command.body = child(_WIRE.Multi, command)
    multi.sub = _SELECTOR
    body = multi.sub_body = child(_WIRE.ShortEnergeticSelector, multi)
    body.mode_id = mode_id
    body.sensitivity = sensitivity
    used = 2
    if body.mode_id == _CODES.rhythm:
        body.style = int(calm)
        used += 1
    if body.mode_id != _CODES.energetic:
        body.has_fixed_colour = int(colour is not None)
        used += 1
        if colour is not None:
            body.rgb = rgb_node(body, colour)
            used += 3
    body.unknown_tail = bytes(_BODY_BYTES - used)
    return serialize_frame(root)


def _piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """Long strips all start with the same number of pieces."""
    pieces = 7 if lights >= LONG_STRIP_LIGHTS else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    return day_and_night(pieces, count=count, speed=Span(1, 100, 20), gradient=False, colours=(1, 8))


def uploaded_effects(lights: int) -> tuple[MusicMode, ...]:
    return sensitivity_alone(
        separation(lights, point=Span(1, 5, 3), gradient=False, colours=(1, 8)),
        hopping(lights, background=None, brightness=Span(0, 50, 25), colours=(1, 8)),
        _piano_keys(lights),
        fountain(lights, fewest_pieces=1, direction="two_way", colours=(1, 8)),
        _day_and_night(lights),
        MusicMode(
            "bloom",
            MusicCode.bloom,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            supports_calm=True,
            calm_settings={True: {"rhythm_speed": 20}, False: {"rhythm_speed": 80}},
            colour_modes=(),
            default_colour_mode=None,
            label=music_labels.BLOOM,
            palette_range=(1, 8),
        ),
        MusicMode(
            "shiny",
            MusicCode.shiny,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
            supports_calm=True,
            calm_settings={
                True: {"minimum_brightness": 20, "maximum_brightness": 70},
                False: {"minimum_brightness": 5, "maximum_brightness": 100},
            },
            colour_modes=(),
            default_colour_mode=None,
            label=music_labels.SHINY,
            palette_range=(1, 8),
        ),
    )
