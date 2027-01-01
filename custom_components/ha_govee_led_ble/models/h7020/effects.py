"""Music, palette and layered effects for the bulb string."""

from typing import Any

from ...protocol.writers import standard_commands
from ...protocol.writers.effect_bodies import QuantitySelection, RandomSelection
from .. import music_labels
from ..authoring import SAME_FAMILIES
from ..layer_patterns import edit_ribbon, edit_spin
from ..layered_presets import (
    Colours,
    LayeredAreaSpec,
    LayeredBrightnessBlock,
    LayeredDistributionSpec,
    LayeredLayerSpec,
    LayeredMovementSpec,
    Level,
    TemplateEditor,
)
from ..music import BY_LAMP, MusicCode
from ..music_replies import MusicReading, described_music, teaching, without_style
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    LayeredPreset,
    MusicMode,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Rgb,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_WHOLE = PaletteSubstyle(0, "whole", "Whole")
_CYCLE = PaletteSubstyle(2, "cycle", "Cycle")
_SECTIONS = (_WHOLE, PaletteSubstyle(1, "sections", "Subsection"), _CYCLE)
_DIRECTIONS = (
    PaletteSubstyle(9, "clockwise", "Clockwise"),
    PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
)
_MARQUEE = (
    PaletteSubstyle(3, "all", "Straight"),
    PaletteSubstyle(4, "gathered", "Gather"),
    PaletteSubstyle(5, "dispersive", "Disperse"),
)

PALETTE = PaletteSpec(
    families=(
        PaletteFamily(
            0,
            "fade",
            "Fade",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            1,
            "jumping",
            "Jumping",
            (_WHOLE, _CYCLE),
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            2,
            "blinking",
            "Twinkle",
            _SECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            3,
            "marquee",
            "Marquee",
            _MARQUEE,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=3,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            8,
            "stream",
            "Chasing",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            9,
            "flow",
            "Rainbow",
            _DIRECTIONS,
            palette_max=8,
            supports_multi=True,
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=9,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
        PaletteFamily(
            10,
            "chase",
            "Crossing",
            (PaletteSubstyle(0, "default", "Default"),),
            palette_max=3,
            supports_multi=False,
            colours_default=(RED, GREEN, BLUE),
            palette_min=1,
            speed_default=50,
            rate="speed",
            start_style=0,
            style_label="Style",
            speed_min=1,
            speed_max=100,
        ),
    ),
    combined_speed_min=1,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)
_COLOURS = Colours("Colours", "Colours", 1, 8, start=MUSIC_PALETTE)
_SPIN = (_COLOURS, Level("Speed", "Speed", 150, 250, start=248))
_RIBBON = (_COLOURS, Level("Speed", "Speed", 150, 253, start=202))
_STILL = LayeredMovementSpec(0, 0, False, False, 128)
_RIBBON_LAYERS = (
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=True,
        brightness_blocks=(LayeredBrightnessBlock(0, 202, 0, 0, 255, 25),) * 2,
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 2),
        overall_movement=LayeredMovementSpec(0, 0, False, False, 0),
        palette=MUSIC_PALETTE,
        priority=4,
        selected_movement=_STILL,
        selection=RandomSelection(10, 5),
        brightness_algorithm=0,
    ),
    LayeredLayerSpec(
        area=LayeredAreaSpec(0, 0),
        brightness_gradient=False,
        brightness_blocks=(LayeredBrightnessBlock(20, 202, 20, 0, 196, 116),),
        colour_retention=10,
        colour_speed=202,
        distribution=LayeredDistributionSpec(False, 0),
        overall_movement=_STILL,
        palette=MUSIC_PALETTE,
        priority=1,
        selected_movement=_STILL,
        selection=QuantitySelection(
            1,
            continuous=False,
        ),
        brightness_algorithm=0,
    ),
)


def _spin_layers(directions: tuple[int, ...], *, brightness_order: int) -> tuple[LayeredLayerSpec, ...]:
    """One layer for each pair of tenths, each turning its own way."""
    return tuple(
        LayeredLayerSpec(
            area=LayeredAreaSpec(index * 2, 2),
            brightness_gradient=True,
            brightness_blocks=(LayeredBrightnessBlock(10, 128, 10, brightness_order, 255, scope),),
            colour_retention=20,
            colour_speed=speed,
            distribution=LayeredDistributionSpec(False, 0),
            overall_movement=_STILL,
            palette=MUSIC_PALETTE,
            priority=0,
            selected_movement=LayeredMovementSpec(direction, 0, True, True, 248),
            selection=QuantitySelection(
                1,
                continuous=False,
            ),
            brightness_algorithm=0,
        )
        for index, (scope, speed, direction) in enumerate(
            zip((126, 24, 25, 25, 25), (243, 243, 242, 243, 243), directions, strict=True)
        )
    )


LAYERS = (
    LayeredPreset(
        17,
        "Spin 1",
        "advanced",
        TemplateEditor(_spin_layers((3, 1, 3, 1, 3), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
        reply="prefix_status",
    ),
    LayeredPreset(
        18,
        "Spin 2",
        "advanced",
        TemplateEditor(_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
        reply="prefix_status",
    ),
    LayeredPreset(
        19,
        "Colorful",
        "advanced",
        TemplateEditor(_RIBBON_LAYERS, edit_ribbon, _RIBBON),
        scene_code=509,
        reply="prefix_status",
    ),
)
MUSIC = (
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rhythm",
        MusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        default_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label=music_labels.RHYTHM,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "spectrum",
        MusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.SPECTRUM,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
    MusicMode(
        "rolling",
        MusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label=music_labels.ROLLING,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    ),
)


def music_selector(mode_id: int, sensitivity: int, *, calm: bool, colour: Rgb | None) -> bytes:
    """Only Rhythm sends its style; the others send 0."""
    calm = calm and mode_id == MusicCode.rhythm
    return standard_commands.music_selector(mode_id, sensitivity, calm=calm, colour=colour)


def music_reply(data: Any) -> MusicReading:
    """Only Rhythm shows a style, and only Spectrum's reply passes one on."""
    reading = described_music(data)
    if reading.mode == MusicCode.rhythm:
        return teaching(reading, without_style(reading))
    if reading.mode == MusicCode.spectrum:
        return teaching(without_style(reading), reading)
    return without_style(reading)
