"""H60A6 Ceiling Light."""

from ..vocab import (
    ACK,
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    STANDARD_CONFIRM,
    VERSION_READS,
    WHOLE_COLOUR,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    EffectRoute,
    KelvinRange,
    Model,
    NativeFamily,
    NativePreset,
    Part,
    PolledRead,
    ProtocolId,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    When,
    Writers,
    replace,
)

_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})
_SECTIONED = frozenset({ProtocolId(1, 2), ProtocolId(1, 3)})
_OWNER_QUALIFIED = When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"}))

_SEGMENTS = 13
_BLUE_BACKGROUND = ((0, 0, 255),)
_PRESETS = (
    NativePreset(
        1,
        "Native preset 1",
        797,
        NATIVE_BODIES.DiyBody(
            (
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -50, 0, 50, 50, 4, 0, 0, 0, 0),
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -100, 0, 50, 50, 4, 0, 0, 0, 0),
            ),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        2,
        "Native preset 2",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 8, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        3,
        "Native preset 3",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 9, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        4,
        "Native preset 4",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 10, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        5,
        "Native preset 5",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 6),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        6,
        "Native preset 6",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 5),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        7,
        "Native preset 7",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        8,
        "Native preset 8",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 1),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        9,
        "Native preset 9",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(100, MUSIC_PALETTE, 10, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        10,
        "Native preset 10",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(50, MUSIC_PALETTE, 10, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        11,
        "Native preset 11",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        12,
        "Native preset 12",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 0),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        13,
        "Native preset 13",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomGradientLayer(50, MUSIC_PALETTE, 1, 12),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        14,
        "Native preset 14",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SingleParameterLayer(8, 50, MUSIC_PALETTE),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        15,
        "Color Painting",
        774,
        NATIVE_BODIES.PaintBody((NATIVE_BODIES.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
    ),
)
_PARTS = (
    Part("panel", (_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
    Part("ring", tuple(range(1, _SEGMENTS)), 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP})),
)
_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=KelvinRange(2700, 6500))
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.COLOUR_MODE, Clock.STATE)),
    bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}),
)

_WHOLE = {
    "capabilities.rgb": True,
    "capabilities.colour_temp": True,
    "capabilities.segment_rgb": False,
    "capabilities.segment_colour_temp": False,
    "commands": replace(_COMMANDS, segments=1, writers=Writers(static_colour=WHOLE_COLOUR)),
    "parts": (Part("panel", (), 0, frozenset({Capability.BRIGHTNESS})), Part("ring", (), 1)),
}
_SECTIONS = {
    **_WHOLE,
    "capabilities.segment_rgb": True,
    "capabilities.segment_colour_temp": True,
    "commands": _COMMANDS,
    "parts": _PARTS,
}

MODEL = Model(
    sku="H60A6",
    protocol_ids=_PROTOCOL_IDS,
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE}),
    commands=_COMMANDS,
    status=_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},  # no standalone brightness read; bulk replies carry it
    scenes=Scenes("h60a6"),
    effects={
        EffectKind.NATIVE_DIY: EffectRoute(Transfer.A3, Start.DIY, fixed_code=254),
        EffectKind.NATIVE_PAINT: EffectRoute(Transfer.A4, Start.DIY, fixed_code=254),
    },
    native_presets=_PRESETS,
    lights=133,
    native_families={
        774: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
        797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, NATIVE_BODY_SUBTYPE),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
    },
    # The reference offers power-on behaviour to the product type, whatever the identity.
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    rules=(
        Rule(
            "colour and part modes by protocol ID. Deviation: without a protocol ID only firmware 1.00.41 on hardware "
            "1.04.03 gets sections; others keep panel and ring switches without colour",
            cases=(
                Case((When(protocol_ids=frozenset({ProtocolId(1, 3)})),), _SECTIONS),
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2)})),),
                    {
                        **_SECTIONS,
                        "capabilities.segment_colour_temp": False,
                        "parts": tuple(
                            replace(p, capabilities=p.capabilities - {Capability.COLOUR_TEMP}) for p in _PARTS
                        ),
                    },
                ),
                Case((When(protocol_ids=frozenset({ProtocolId(1, 1)})),), _WHOLE),
                Case((_OWNER_QUALIFIED,), _SECTIONS),
            ),
            otherwise={
                **_WHOLE,
                "capabilities.rgb": False,
                "capabilities.colour_temp": False,
                "commands": _COMMANDS,
                "parts": (Part("panel", (), 0), Part("ring", (), 1)),
            },
        ),
        Rule(
            "relative section brightness",
            cases=(Case((When(protocol_ids=_SECTIONED),), {"capabilities.segment_brightness": True}),),
            otherwise={"capabilities.segment_brightness": False},
        ),
        Rule(
            "section reads in the combined status reply. Deviation: firmware 1.00.41 on hardware 1.04.03 without a "
            "protocol ID answers standalone section pages",
            cases=(
                Case(
                    (When(protocol_ids=_SECTIONED),),
                    {"status": replace(_STATUS, bulk=_STATUS.bulk | {Read.SEGMENTS})},
                ),
                Case((When(protocol_ids=_PROTOCOL_IDS),), {"status": _STATUS}),
                Case(
                    (_OWNER_QUALIFIED,),
                    {
                        "status": replace(
                            _STATUS,
                            connect=(*_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        )
                    },
                ),
            ),
            otherwise={"status": _STATUS},
        ),
    ),
)
