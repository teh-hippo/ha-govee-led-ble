"""H612A RGBIC+W Strip Light."""

from .. import capabilities, effects
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    STANDARD_PALETTE,
    VERSION_READS,
    ConnectRead,
    Control,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Scenes,
    SectionColour,
    SectionLayout,
    StandardCommands,
    StandardStatus,
)

MODEL = Model(
    sku="H612A",
    identity=IdentityPolicy(
        protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(2, 1)}),
        reads=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT)),
    ),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(SectionLayout(per_section=2, max_sections=10), lights=20, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        retained_palette=True,
        section_colour=SectionColour.TINT,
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
