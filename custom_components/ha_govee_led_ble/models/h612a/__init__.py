"""H612A RGBIC+W Strip Light."""

from .. import capabilities, effects, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_PALETTE,
    VERSION_READS,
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
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
)

MODEL = Model(
    sku="H612A",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(2, 1)}),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(SectionLayout(per_section=2, max_sections=10), lights=20, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        retained_palette=True,
        mode_kelvin_over_segments=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(recipe=Recipe.RGBIC),
    scenes=Scenes("h612a", scene_formats=frozenset({0, 1})),
    effects=effects.editor_routes,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.NORMAL,
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL, Control.LIGHT_COUNT}),
)
