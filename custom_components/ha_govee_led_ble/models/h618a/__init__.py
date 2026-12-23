"""H618A RGBIC Strip Lights."""

from .. import capabilities, effects, scenes
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    STANDARD_PALETTE,
    Case,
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

_PROTOCOL_3_HARDWARE_3_OR_LATER = When(hardware_at_least="3.00.00", protocol_ids=frozenset({ProtocolId(3, 1)}))

MODEL = Model(
    sku="H618A",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(2, 1), ProtocolId(3, 1)})),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(sections=15, lights=15, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        retained_palette=True, section_colour=SectionColour.TINT, queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY)
    ),
    music=Music(recipe=Recipe.RGBIC),
    scenes=Scenes("h618a"),
    effects=effects.editor_routes,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.RGBIC,
    rules=(
        Rule(
            "segment read-back. Deviation: four per page observed on 3/1 hardware 3.08.01, firmware 1.00.11; the "
            "reference reads three",
            cases=(Case((_PROTOCOL_3_HARDWARE_3_OR_LATER,), Outcome(status_segment_group_size=4)),),
            otherwise=Outcome(status_segment_group_size=3),
        ),
        Rule(
            "scene format 1. Deviation: accepted on 3/1 hardware 3.08.01, firmware 1.00.11 despite 1.00.11 < 1.06.00",
            cases=(
                Case(
                    (When("1.06.00", "1.00.02"), _PROTOCOL_3_HARDWARE_3_OR_LATER),
                    Outcome(scenes_operations=scenes.operations_with_all_layered_formats),
                ),
            ),
            otherwise=Outcome(scenes_operations=scenes.operations_with_layered_format_zero),
        ),
    ),
)
