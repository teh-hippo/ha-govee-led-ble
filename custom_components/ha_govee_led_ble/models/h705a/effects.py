"""H705A menus: music, palettes and layered presets."""

from ...protocol.writers import effect_bodies
from ...protocol.writers.counted_palette_music import music_body, selector
from ...protocol.writers.effect_bodies import QuantitySelection
from .. import music_labels
from ..authoring import SAME_FAMILIES, PaletteEffect, PaletteSubstyle
from ..layer_patterns import edit_spin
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
from ..vocab import (
    BLUE,
    CYAN,
    GREEN,
    ORANGE,
    PALETTE_BLINKING,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    RED,
    VIOLET,
    YELLOW,
    CountedPaletteMusic,
    LayeredPreset,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteSpec,
    Rgb,
    counted_palette,
)

MUSIC_PALETTE: tuple[Rgb, ...] = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)

_DIRECTION = MusicParameterSpec.choice(
    CountedPaletteMusic.Rotation.clockwise,
    CountedPaletteMusic.Rotation.clockwise,
    CountedPaletteMusic.Rotation.counterclockwise,
    labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise"},
    label="Direction",
)

GRADIENT = PaletteEffect(
    0,
    "fade",
    "Gradient",
    (
        PaletteSubstyle(0, "whole", "Whole"),
        PaletteSubstyle(1, "sections", "Subsection"),
        PaletteSubstyle(2, "cycle", "Cycle"),
    ),
    "speed",
)
PALETTE = PaletteSpec(
    families=(
        GRADIENT.offer(
            "whole",
            "sections",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PALETTE_JUMPING.offer(
            "whole",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PALETTE_BLINKING.offer(
            "whole",
            "sections",
            "cycle",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PALETTE_MARQUEE.offer(
            "all",
            "gathered",
            "dispersive",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="all",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PALETTE_STREAM.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
        PALETTE_FLOW.offer(
            "clockwise",
            "counter_clockwise",
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
            speed_min=0,
            speed_max=100,
        ),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)
_COLOURS = Colours("Colours", "Colours", 1, 8, start=MUSIC_PALETTE)
_SPIN = (_COLOURS, Level("Speed", "Speed", 150, 250, start=248))
_STILL = LayeredMovementSpec(0, 0, False, False, 128)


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


LAYERED_PRESETS = (
    LayeredPreset(
        17,
        "Spin 1",
        "advanced",
        TemplateEditor(_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
    LayeredPreset(
        18,
        "Spin 2",
        "advanced",
        TemplateEditor(_spin_layers((1, 3, 1, 3, 1), brightness_order=3), edit_spin, _SPIN),
        scene_code=508,
    ),
)
MUSIC = counted_palette(
    MusicMode(
        "energetic",
        MusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ENERGIC,
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
    ),
    MusicMode(
        "shiny",
        CountedPaletteMusic.OutdoorMode.shiny,
        MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.SHINY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "jumping",
        CountedPaletteMusic.OutdoorMode.jumping,
        MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
        palette_range=(2, 8),
        parameters={"direction": _DIRECTION},
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.HEART_BEATING,
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "hopping",
        CountedPaletteMusic.OutdoorMode.hopping,
        MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
        parameters={
            "background": MusicParameterSpec(
                "colour",
                (0, 0, 0),
                allow_none=False,
                label="Background colour",
            ),
            "relative_brightness": MusicParameterSpec(
                "number",
                15,
                minimum=0,
                maximum=50,
                counted=False,
                allow_none=False,
                label="Relative brightness",
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.HOPPING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    MusicMode(
        "firefly",
        CountedPaletteMusic.OutdoorMode.firefly,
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
    MusicMode(
        "rolling",
        CountedPaletteMusic.OutdoorMode.rolling,
        MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
        parameters={"direction": _DIRECTION},
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label=music_labels.ROLLING,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
    ),
    upload=music_body,
    starts=selector,
)
