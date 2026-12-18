"""H705A permanent outdoor lights."""

from .. import outdoor_lights, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    VERSION_READS,
    Capability,
    Case,
    ConfiguredStrings,
    ConnectRead,
    Control,
    Geometry,
    KelvinRange,
    Model,
    Outcome,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    When,
)

_REFRESH = ProtocolId(1, 1)
_MANUAL = ProtocolId(1, 2)

MODEL = Model(
    sku="H705A",
    protocol_ids=frozenset({_REFRESH, _MANUAL}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(
        SectionLayout(4, 27, round_up=False, max_lights=108),
        lights=36,
    ),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000), kelvin_direct_rgb=(0, 0, 0)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "The installation report listener checks the protocol code separately from the settings screen",
            cases=(Case((When(protocol_ids=frozenset({_REFRESH})),), Outcome(status_reports_light_count=True)),),
            otherwise=Outcome(status_reports_light_count=False),
        ),
        Rule(
            "Installation refresh requires protocol 1/1",
            cases=(Case((When(protocol_ids=frozenset({_REFRESH})),), Outcome(refresh_installation=True)),),
            otherwise=Outcome(refresh_installation=False),
        ),
        Rule(
            "The manual string selector requires the registered non-refresh protocol",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({_MANUAL})),),
                    Outcome(geometry_configured_strings=ConfiguredStrings(12, 9), controls_configured_strings=True),
                ),
            ),
            otherwise=Outcome(geometry_configured_strings=None, controls_configured_strings=False),
        ),
    ),
    scenes=Scenes("h705a", scene_formats=frozenset({0, 1})),
    effects=outdoor_lights.EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=outdoor_lights.PALETTE,
    layered_presets=outdoor_lights.LAYERED_PRESETS,
    music=outdoor_lights.MUSIC,
)
