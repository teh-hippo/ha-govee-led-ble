"""H7020 outdoor bulb strings."""

from .. import status
from ..vocab import (
    BULB_RIBBON,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_SELECTOR_DYNAMIC_RHYTHM,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    STRIP_NON_MUSIC_FAMILIES,
    VERSION_READS,
    WORKSHOP_ROUTE,
    Capability,
    Case,
    Clock,
    ConfiguredStrings,
    ConnectRead,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    LayeredPreset,
    Model,
    Music,
    Outcome,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    bulb_spin_layers,
    replace,
)

_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})
_IDENTITY_READS = (*VERSION_READS, ConnectRead(Read.CONFIGURED_STRINGS))

_SUPPORTED = Outcome(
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
    controls=frozenset({Control.CONFIGURED_STRINGS, Control.POWER_ON_BEHAVIOUR}),
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.LAYERED: WORKSHOP_ROUTE,
    },
    layered_presets=(
        LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((3, 1, 3, 1, 3)), scene_code=508),
        LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
        LayeredPreset(19, "Ribbon", "advanced", BULB_RIBBON, scene_code=509),
    ),
    music=Music(modes=STANDARD_MUSIC_MODES),
    palette=replace(STANDARD_PALETTE, families=STRIP_NON_MUSIC_FAMILIES, combined_speed_min=1),
    scenes=Scenes("h7020", scene_formats=frozenset({0, 1})),
    status=StandardStatus(
        segment_group_size=3,
        connect=(*_IDENTITY_READS, *status.connection_reads, *SEGMENT_READS, ConnectRead(Read.GRADUAL, optional=True)),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
)
_BASE_CAPABILITIES = frozenset({Capability.POWER, Capability.BRIGHTNESS})
_BASE_STATUS = StandardStatus(
    connect=(*_IDENTITY_READS, ConnectRead(Read.POWER), ConnectRead(Read.BRIGHTNESS)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.BRIGHTNESS, Clock.STATE)),
)
MODEL = Model(
    sku="H7020",
    protocol_ids=_IDS,
    capabilities=_BASE_CAPABILITIES,
    geometry=Geometry(SectionLayout(1, 30, max_lights=30), lights=30, configured_strings=ConfiguredStrings(15, 2)),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000),
        kelvin_direct_rgb=(0, 0, 0),
        writers=Writers(music_selector=MUSIC_SELECTOR_DYNAMIC_RHYTHM),
        boolean_power_on=True,
    ),
    status=_BASE_STATUS,
    rules=(
        Rule(
            "Outdoor bulb string admission requires protocol 1/1 or 2/1",
            cases=(Case((When(protocol_ids=_IDS),), _SUPPORTED),),
            otherwise=Outcome(
                capabilities=_BASE_CAPABILITIES,
                controls=frozenset(),
                effects={},
                layered_presets=(),
                music=None,
                palette=None,
                scenes=None,
                status=_BASE_STATUS,
            ),
        ),
    ),
)
