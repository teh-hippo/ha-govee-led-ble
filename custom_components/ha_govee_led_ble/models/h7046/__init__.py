"""H7046 Outdoor Chromatic String Lights."""

from .. import capabilities
from ..vocab import (
    CHROMATIC_SCENE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    Capability,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Read,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
)

MODEL = Model(
    sku="H7046",
    experimental=True,
    confirmation_issue=851,
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
    require_listed_protocol_id=True,
    capabilities=capabilities.segmented_rgbic - {Capability.MUSIC},
    geometry=Geometry(SectionLayout(55, 20, round_up=False), lights=1100),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        connect=(),
        bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.PHYSICAL_IC_COUNT, Read.SEGMENTS),
        segment_group_size=1,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    scenes=Scenes("h7046", native_upload=CHROMATIC_SCENE),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.GROUPED: EDITOR_ROUTE},
    palette=PaletteSpec(
        families=(
            PaletteFamily(
                10,
                "dyeing",
                "Dyeing",
                (
                    PaletteSubstyle(3, "up", "Up"),
                    PaletteSubstyle(4, "down", "Down"),
                    PaletteSubstyle(9, "cycle", "Cycle"),
                ),
                layout="bulb",
                palette_min=2,
                supports_multi=False,
            ),
        ),
    ),
)
