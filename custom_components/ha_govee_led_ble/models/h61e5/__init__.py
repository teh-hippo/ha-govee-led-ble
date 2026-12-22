"""H61E5 RGBIC COB Strip Light Pro."""

from .. import effects, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_PALETTE,
    VERSION_READS,
    Capability,
    ConnectRead,
    Control,
    Geometry,
    KelvinRange,
    Model,
    Music,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    RgbicMusicOptions,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
)

MODEL = Model(
    sku="H61E5",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
        }
    ),
    geometry=Geometry(SectionLayout(per_section=3, max_sections=12), lights=36, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500), kelvin_direct_rgb=(0, 0, 0)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(recipe=Recipe.RGBIC, rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True)),
    scenes=Scenes("h61e5", scene_formats=frozenset({0, 1})),
    effects=effects.editor_routes,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.NORMAL,
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL, Control.LIGHT_COUNT}),
)
