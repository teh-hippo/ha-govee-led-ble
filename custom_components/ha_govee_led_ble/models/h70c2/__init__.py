"""H70C2 RGBIC string lights."""

from .. import capabilities, effects
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    GRAFFITI_MUSIC_MODE,
    PHYSICAL_IC_PAINT,
    SPRAWL_MUSIC_MODE,
    STANDARD_PALETTE,
    Case,
    Control,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    Outcome,
    PaletteFamily,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Recipe,
    RgbicMusicOptions,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    replace,
)

_EXTENDED_PALETTE = replace(
    STANDARD_PALETTE,
    families=(
        *STANDARD_PALETTE.families,
        PaletteFamily(
            138,
            "stacking",
            "Stacking",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
        ),
        PaletteFamily(
            139,
            "colorful",
            "Colorful",
            (
                PaletteSubstyle(9, "clockwise", "Clockwise"),
                PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
            ),
        ),
        PaletteFamily(
            140,
            "strike",
            "Strike",
            (PaletteSubstyle(0, "default", "Default"),),
            supports_multi=False,
            layout="strike",
            tail=(20, 80),
        ),
    ),
)

MODEL = Model(
    sku="H70C2",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(sections=10, lights=200, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        segment_group_size=4,
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True, energetic_companion=True),
    ),
    scenes=Scenes("h70c2", scene_formats=frozenset({0, 1})),
    effects=effects.editor_routes,
    paint=PHYSICAL_IC_PAINT,
    layered_recipe=Recipe.RGBIC,
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL}),
    rules=(
        Rule(
            "music modes",
            cases=(Case((When("1.00.09"),), Outcome(music_modes=(SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE))),),
            otherwise=Outcome(music_modes=()),
        ),
        Rule(
            "palette families",
            cases=(Case((When("1.00.14"),), Outcome(palette=_EXTENDED_PALETTE)),),
            otherwise=Outcome(palette=STANDARD_PALETTE),
        ),
    ),
)
