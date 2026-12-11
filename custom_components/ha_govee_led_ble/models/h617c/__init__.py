"""H617C LED Strip."""

from ..vocab import (
    COLOUR_MODE_1,
    PHYSICAL_IC_PAINT,
    STANDARD_EFFECTS,
    STANDARD_PALETTE,
    Capability,
    Case,
    Control,
    KelvinRange,
    Model,
    ProtocolId,
    Queries,
    Rule,
    SceneGeometry,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    rgbic_layered_presets,
    rgbic_music,
)

_LIGHTS = 30

MODEL = Model(
    sku="H617C",
    protocol_ids=frozenset({ProtocolId(10, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
        }
    ),
    commands=StandardCommands(segments=15, kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(segment_group_size=3, retained_palette=True, queries=Queries(colour_mode=COLOUR_MODE_1)),
    music=rgbic_music(_LIGHTS),
    scenes=Scenes("h617c", geometry=SceneGeometry(physical_ic_count=_LIGHTS)),
    effects=STANDARD_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(_LIGHTS),
    lights=_LIGHTS,
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)
