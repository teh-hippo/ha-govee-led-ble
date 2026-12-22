"""Govee Permanent Outdoor Lights 2, 150 ft."""

from .. import capabilities, outdoor_lights, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    VERSION_READS,
    WIFI_VERSION_READS,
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

_SCENE_GROUP_PROTOCOLS = frozenset({ProtocolId(1, 2), ProtocolId(2, 1)})

MODEL = Model(
    sku="H705F",
    protocol_ids=frozenset({ProtocolId(1, 1)}) | _SCENE_GROUP_PROTOCOLS,
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(
        SectionLayout(4, 27, round_up=False, max_lights=108),
        lights=108,
        configured_strings=ConfiguredStrings(12, 9),
    ),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(
            *VERSION_READS,
            *WIFI_VERSION_READS,
            ConnectRead(Read.PHYSICAL_IC_COUNT),
            *status.connection_reads,
            *SEGMENT_READS,
        ),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=outdoor_lights.MUSIC,
    scenes=Scenes("h705f", scene_formats=frozenset({0, 1})),
    effects=outdoor_lights.EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=outdoor_lights.PALETTE,
    layered_presets=outdoor_lights.LAYERED_PRESETS,
    controls=frozenset(
        {Control.POWER_ON_BEHAVIOUR, Control.BRIGHTNESS_MODE, Control.CONFIGURED_STRINGS, Control.GRADUAL}
    ),
    rules=(
        Rule(
            "Scene groups require a compatible protocol and one of two Wi-Fi controller revisions",
            cases=(
                Case(
                    (
                        When(
                            protocol_ids=_SCENE_GROUP_PROTOCOLS,
                            wifi_hardware_at_least="1.04.01",
                            wifi_firmware_at_least="1.02.05",
                        ),
                        When(
                            protocol_ids=_SCENE_GROUP_PROTOCOLS,
                            wifi_hardware_at_least="1.07.00",
                            wifi_firmware_at_least="1.01.09",
                        ),
                    ),
                    Outcome(scene_groups=True),
                ),
            ),
            otherwise=Outcome(scene_groups=False),
        ),
    ),
)
