"""H613B 10 m RGB LED Strip."""

from .. import status, whole_light
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    RGB_SCENE_OPERATIONS,
    STANDARD_CONFIRM,
    VERSION_READS,
    WHOLE_BASIC_FAMILIES,
    Capability,
    Clock,
    Geometry,
    KelvinRange,
    Model,
    Music,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Scenes,
    StandardCommands,
    StandardStatus,
)

_PROTOCOL_IDS = frozenset({ProtocolId(10, 1), ProtocolId(10, 2), ProtocolId(0xFFFF, 0xFF)})

MODEL = Model(
    sku="H613B",
    protocol_ids=_PROTOCOL_IDS,
    protocol_routes=((("ihoment_", "Govee_", "Minger_", "GBK_", "GV"), _PROTOCOL_IDS),),
    require_named_protocol_id=True,
    require_listed_protocol_id=True,
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(sections=1),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        companion_kelvin=KelvinRange(2000, 9000),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(),
    scenes=Scenes("h613b", operations=RGB_SCENE_OPERATIONS),
    palette=PaletteSpec(families=WHOLE_BASIC_FAMILIES, basic_speed_min=0, combined_speed_min=0),
    rules=(
        whole_light.brightness,
        whole_light.colour_write,
        whole_light.colour_reply,
        whole_light.palette_transfer,
        *whole_light.music,
        whole_light.music_modes,
        whole_light.scene_uploads_from_code_two,
    ),
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.COLOUR_MODE, Capability.COLOUR_TEMP: Read.COLOUR_MODE},
)
