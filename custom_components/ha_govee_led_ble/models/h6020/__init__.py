"""H6020 Table Lamp 2 Pro x Sound by JBL."""

from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    NATIVE_BODY_SUBTYPE,
    Capability,
    Case,
    Control,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    NativeFamily,
    Outcome,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    Transfer,
    When,
    replace,
)

_STATUS = StandardStatus(
    segment_group_size=3, section_colour=SectionColour.RETAIN, queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY)
)
_CONTROLS = frozenset({Control.GRADUAL})

MODEL = Model(
    sku="H6020",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})),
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
    geometry=Geometry(sections=6, lights=250),
    effects={
        EffectKind.SPATIAL: replace(EDITOR_ROUTE, encoding="matrix_motion"),
        EffectKind.DRAWING: replace(EDITOR_ROUTE, encoding="raster", transfer=Transfer.WORD_INDEX),
    },
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=_STATUS,
    scenes=Scenes("h6020"),
    native_families={
        764: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE),
        770: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE),
    },
    rules=(
        Rule(
            "Protocol 1/3 adds the touch key setting to the packed device flags",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 3)})),),
                    Outcome(
                        controls=_CONTROLS | {Control.TOUCH_KEY},
                        status=replace(_STATUS, bulk=frozenset({Read.TOUCH_KEY})),
                    ),
                ),
            ),
            otherwise=Outcome(controls=_CONTROLS, status=_STATUS),
        ),
    ),
)
