"""H6020 Table Lamp 2 Pro x Sound by JBL."""

from ..vocab import (
    COLOUR_MODE_1,
    NATIVE_BODY_SUBTYPE,
    Capability,
    Control,
    EffectKind,
    KelvinRange,
    Model,
    NativeFamily,
    ProtocolId,
    Queries,
    Scenes,
    StandardCommands,
    StandardStatus,
    Transfer,
)

MODEL = Model(
    sku="H6020",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
        }
    ),
    commands=StandardCommands(segments=6, kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(segment_group_size=3, queries=Queries(colour_mode=COLOUR_MODE_1)),
    scenes=Scenes("h6020"),
    lights=250,
    native_families={
        764: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, NATIVE_BODY_SUBTYPE),
        770: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
    },
    controls=frozenset({Control.GRADUAL}),
    experimental=True,
    confirmation_issue=839,
)
