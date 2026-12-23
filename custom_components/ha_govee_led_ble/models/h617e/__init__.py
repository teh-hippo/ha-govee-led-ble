"""H617E LED Strip."""

from .. import capabilities, effects, scenes
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    STANDARD_PALETTE,
    Case,
    Control,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    Outcome,
    ProtocolId,
    Queries,
    Recipe,
    Rule,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    When,
)

MODEL = Model(
    sku="H617E",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(10, 1)})),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(sections=15, lights=30, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        segment_group_size=3,
        retained_palette=True,
        section_colour=SectionColour.TINT,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(recipe=Recipe.RGBIC),
    scenes=Scenes("h617e"),
    effects=effects.editor_routes,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.NORMAL,
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "scene format 1",
            cases=(
                Case(
                    (When("1.06.00", "1.00.03"),), Outcome(scenes_operations=scenes.operations_with_all_layered_formats)
                ),
            ),
            otherwise=Outcome(scenes_operations=scenes.operations_with_layered_format_zero),
        ),
    ),
)
