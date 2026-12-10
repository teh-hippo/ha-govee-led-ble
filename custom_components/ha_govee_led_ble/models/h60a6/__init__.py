"""H60A6: a ceiling panel and ring, with native layer and point-group uploads."""

from ..vocab import (
    ACK,
    CEILING_NATIVE_PRESETS,
    NATIVE_BODY_SUBTYPE,
    STANDARD_CONFIRM,
    VERSION_READS,
    WHOLE_COLOUR,
    WIFI_VERSION_READS,
    Capability,
    Case,
    Clock,
    ConnectRead,
    EffectKind,
    EffectRoute,
    KelvinRange,
    Model,
    NativeFamily,
    Part,
    PolledRead,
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

_PROTOCOL_IDS = frozenset({(1, 1), (1, 2), (1, 3)})
_SECTIONED = frozenset({(1, 2), (1, 3)})
_OWNER_QUALIFIED = When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"}))

_SEGMENTS = 13
_PARTS = (
    Part("panel", (_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
    Part("ring", tuple(range(1, _SEGMENTS)), 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP})),
)
_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=KelvinRange(2700, 6500))
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, *WIFI_VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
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
    native_presets=CEILING_NATIVE_PRESETS,
    lights=133,
    native_families={
        774: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
        797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, NATIVE_BODY_SUBTYPE),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
    },
    power_on_behaviour=True,  # the reference offers it to the product type, whatever the identity
    rules=(
        Rule(
            "colour and part modes by protocol ID. Deviation: without a protocol ID only firmware 1.00.41 on hardware "
            "1.04.03 gets sections; others keep panel and ring switches without colour",
            cases=(
                Case((When(protocol_ids=frozenset({(1, 3)})),), _SECTIONS),
                Case(
                    (When(protocol_ids=frozenset({(1, 2)})),),
                    {
                        **_SECTIONS,
                        "capabilities.segment_colour_temp": False,
                        "parts": tuple(
                            replace(p, capabilities=p.capabilities - {Capability.COLOUR_TEMP}) for p in _PARTS
                        ),
                    },
                ),
                Case((When(protocol_ids=frozenset({(1, 1)})),), _WHOLE),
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
