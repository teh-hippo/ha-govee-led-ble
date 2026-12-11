"""H60A1 Ceiling Light."""

from ..vocab import (
    ACK,
    COLOUR_MODE_1,
    DIY_ROUTE,
    STANDARD_CONFIRM,
    VERSION_READS,
    Capability,
    Case,
    Clock,
    ConnectRead,
    EffectKind,
    KelvinRange,
    Model,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    palette_families,
    replace,
)

_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.COLOUR_MODE, Clock.STATE)),
    queries=Queries(colour_mode=COLOUR_MODE_1),
)
_PALETTE_ROUTE = replace(DIY_ROUTE, fixed_code=254)

MODEL = Model(
    sku="H60A1",
    protocol_ids=_PROTOCOL_IDS,
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE}),
    commands=StandardCommands(segments=14, kelvin=KelvinRange(2700, 6500)),
    status=_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},  # panel brightness is write-only on H60A1
    scenes=Scenes("h60a1", scene_formats=frozenset({0, 1})),
    effects={EffectKind.PALETTE: _PALETTE_ROUTE, EffectKind.PALETTE_COMBINED: _PALETTE_ROUTE},
    palette=PaletteSpec(families=palette_families(whole_label="Whole light", include_music=False, chase_max=8)),
    lights=14,
    rules=(
        Rule(
            "colour temperature range by hardware version",
            cases=(Case((When(hardware_at_least="1.04.03"),), {"commands.kelvin": KelvinRange(2700, 6500)}),),
            otherwise={"commands.kelvin": KelvinRange(2200, 6500)},
        ),
        Rule(
            "colour and fourteen-section reads by protocol ID. Deviation: without a protocol ID only firmware "
            "1.02.20 on hardware 1.04.03 gets colour and sections; other identities without an ID keep power, "
            "brightness, scenes and palette effects only",
            cases=(
                Case(
                    (
                        When(protocol_ids=_PROTOCOL_IDS),
                        When(firmware_one_of=frozenset({"1.02.20"}), hardware_one_of=frozenset({"1.04.03"})),
                    ),
                    {
                        "capabilities.rgb": True,
                        "capabilities.colour_temp": True,
                        "capabilities.segment_rgb": True,
                        "status": replace(
                            _STATUS,
                            connect=(*_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        ),
                    },
                ),
            ),
            otherwise={
                "capabilities.rgb": False,
                "capabilities.colour_temp": False,
                "capabilities.segment_rgb": False,
                "status": _STATUS,
            },
        ),
    ),
)
