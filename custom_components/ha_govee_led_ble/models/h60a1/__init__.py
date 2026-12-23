"""H60A1 Ceiling Light."""

from ..vocab import (
    ACK,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    STANDARD_CONFIRM,
    Capability,
    Case,
    Clock,
    ConnectRead,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Outcome,
    PaletteSpec,
    PaletteSubstyle,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    replace,
)

_WHOLE = PaletteSubstyle(0, "whole", "Whole light")
_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(2, 2)})
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.COLOUR_MODE, Clock.STATE)),
    queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
)

MODEL = Model(
    sku="H60A1",
    identity=IdentityPolicy(protocol_ids=_PROTOCOL_IDS),
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE}),
    geometry=Geometry(sections=14, lights=14),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},  # panel brightness is write-only on H60A1
    scenes=Scenes("h60a1", scene_formats=frozenset({0, 1})),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EDITOR_ROUTE},
    palette=PaletteSpec(
        families=(
            replace(PALETTE_FADE, substyles=(_WHOLE, *PALETTE_FADE.substyles[1:])),
            replace(PALETTE_JUMPING, substyles=(_WHOLE, *PALETTE_JUMPING.substyles[1:])),
            replace(PALETTE_BLINKING, substyles=(_WHOLE, *PALETTE_BLINKING.substyles[1:])),
            PALETTE_MARQUEE,
            PALETTE_STREAM,
            PALETTE_FLOW,
            replace(PALETTE_CHASE, palette_max=8),
        ),
        basic_speed_min=0,
    ),
    rules=(
        Rule(
            "colour temperature range by hardware version",
            cases=(Case((When(hardware_at_least="1.04.03"),), Outcome(commands_kelvin=KelvinRange(2700, 6500))),),
            otherwise=Outcome(commands_kelvin=KelvinRange(2200, 6500)),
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
                    Outcome(
                        capabilities_rgb=True,
                        capabilities_colour_temp=True,
                        capabilities_segment_rgb=True,
                        status=replace(
                            _STATUS,
                            connect=(*_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        ),
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities_rgb=False,
                capabilities_colour_temp=False,
                capabilities_segment_rgb=False,
                status=_STATUS,
            ),
        ),
    ),
)
