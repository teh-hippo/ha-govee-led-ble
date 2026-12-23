"""H60A6 Ceiling Light."""

from ..vocab import (
    ACK,
    EDITOR_ROUTE,
    FIXED_DIY_DESTINATION,
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    STANDARD_CONFIRM,
    WHOLE_COLOUR,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    EffectRoute,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    NativeFamily,
    NativePreset,
    Outcome,
    PaintSpec,
    PaintStyle,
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

_SECTION_TEMPERATURE = frozenset({ProtocolId(1, 3), ProtocolId(1, 4)})
_SECTIONED = _SECTION_TEMPERATURE | {ProtocolId(1, 2)}
_PROTOCOL_IDS = _SECTIONED | {ProtocolId(1, 1)}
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
        798,
        NATIVE_BODIES.PaintBody((NATIVE_BODIES.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
    ),
)
_PARTS = (
    Part("panel", (_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
    Part("ring", tuple(range(1, _SEGMENTS)), 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP})),
)
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.COLOUR_MODE, Clock.STATE)),
    bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}),
)

_WHOLE = Outcome(
    capabilities_rgb=True,
    capabilities_colour_temp=True,
    capabilities_segment_rgb=False,
    capabilities_segment_colour_temp=False,
    geometry_sections=1,
    commands_writers=Writers(static_colour=WHOLE_COLOUR),
    parts=(Part("panel", (), 0, frozenset({Capability.BRIGHTNESS})), Part("ring", (), 1)),
)
_SECTIONS = replace(
    _WHOLE,
    capabilities_segment_rgb=True,
    capabilities_segment_colour_temp=True,
    geometry_sections=_SEGMENTS,
    commands_writers=Writers(),
    parts=_PARTS,
)

MODEL = Model(
    sku="H60A6",
    identity=IdentityPolicy(protocol_ids=_PROTOCOL_IDS),
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE}),
    geometry=Geometry(sections=_SEGMENTS, lights=133),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},  # no standalone brightness read; bulk replies carry it
    scenes=Scenes("h60a6"),
    paint=PaintSpec(
        addressing="lights",
        background=(255, 255, 255),
        default_style="flash",
        styles=(
            PaintStyle(1, "flash", "Flash"),
            PaintStyle(2, "breathe", "Breathe"),
            PaintStyle(3, "clockwise", "Clockwise"),
            PaintStyle(4, "counter_clockwise", "Counterclockwise"),
            PaintStyle(5, "contract", "Contract"),
            PaintStyle(6, "expand", "Expand"),
            PaintStyle(7, "cross", "Cross"),
        ),
        # Centre, then five rings from the inside out, each in editor order.
        wire_indices=(
            132,
            *range(125, 119, -1),
            *range(131, 125, -1),
            *range(106, 95, -1),
            *range(119, 106, -1),
            *range(76, 59, -1),
            *range(95, 76, -1),
            *range(34, 11, -1),
            *range(59, 34, -1),
            *range(5, -1, -1),
            *range(11, 5, -1),
        ),
    ),
    effects={
        EffectKind.SPATIAL: EDITOR_ROUTE,
        EffectKind.PAINTED: EffectRoute(Transfer.WORD_INDEX, Start.DIY, fixed_code=800),
        EffectKind.NATIVE_DIY: EffectRoute(Transfer.BYTE_INDEX, Start.DIY, fixed_code=FIXED_DIY_DESTINATION),
        EffectKind.NATIVE_PAINT: EffectRoute(Transfer.WORD_INDEX, Start.DIY, fixed_code=FIXED_DIY_DESTINATION),
    },
    native_presets=_PRESETS,
    native_families={
        797: NativeFamily(
            EffectKind.NATIVE_DIY,
            Transfer.BYTE_INDEX,
            NATIVE_BODY_SUBTYPE,
            spatial_variants=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14),
            marked=True,
        ),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
    },
    # The reference offers power-on behaviour to the product type, whatever the identity.
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    rules=(
        Rule(
            "colour and part modes by protocol ID. Deviation: without a protocol ID only firmware 1.00.41 on hardware "
            "1.04.03 gets sections; others keep panel and ring switches without colour",
            cases=(
                Case((When(protocol_ids=_SECTION_TEMPERATURE),), _SECTIONS),
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2)})),),
                    replace(
                        _SECTIONS,
                        capabilities_segment_colour_temp=False,
                        parts=tuple(replace(p, capabilities=p.capabilities - {Capability.COLOUR_TEMP}) for p in _PARTS),
                    ),
                ),
                Case((When(protocol_ids=frozenset({ProtocolId(1, 1)})),), _WHOLE),
                Case((_OWNER_QUALIFIED,), _SECTIONS),
            ),
            otherwise=replace(
                _WHOLE,
                capabilities_rgb=False,
                capabilities_colour_temp=False,
                geometry_sections=_SEGMENTS,
                commands_writers=Writers(),
                parts=(Part("panel", (), 0), Part("ring", (), 1)),
            ),
        ),
        Rule(
            "relative section brightness",
            cases=(Case((When(protocol_ids=_SECTIONED),), Outcome(capabilities_segment_brightness=True)),),
            otherwise=Outcome(capabilities_segment_brightness=False),
        ),
        Rule(
            "section reads in the combined status reply. Deviation: firmware 1.00.41 on hardware 1.04.03 without a "
            "protocol ID answers standalone section pages",
            cases=(
                Case(
                    (When(protocol_ids=_SECTIONED),),
                    Outcome(status=replace(_STATUS, bulk=_STATUS.bulk | {Read.SEGMENTS})),
                ),
                Case((When(protocol_ids=_PROTOCOL_IDS),), Outcome(status=_STATUS)),
                Case(
                    (_OWNER_QUALIFIED,),
                    Outcome(
                        status=replace(
                            _STATUS,
                            connect=(*_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        )
                    ),
                ),
            ),
            otherwise=Outcome(status=_STATUS),
        ),
    ),
)
