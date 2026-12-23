"""H6008 Smart LED Bulb."""

from .. import status
from ..vocab import (
    BOUNDED_PICKER_WHOLE_COLOUR,
    BRANDED_AND_GBK_NAMES,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_SCENE_OPERATIONS,
    STANDARD_CONFIRM,
    WHOLE_LIGHT_PALETTE,
    Capability,
    Clock,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Pacing,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Scenes,
    StandardCommands,
    StandardStatus,
    Writers,
)

_PROTOCOL_IDS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})

MODEL = Model(
    sku="H6008",
    identity=IdentityPolicy(
        protocol_ids=_PROTOCOL_IDS,
        protocol_routes=(((*BRANDED_AND_GBK_NAMES, "GV"), _PROTOCOL_IDS),),
        require_named_protocol_id=True,
        require_listed_protocol_id=True,
    ),
    capabilities=frozenset(
        {Capability.POWER, Capability.BRIGHTNESS, Capability.RGB, Capability.COLOUR_TEMP, Capability.SCENE}
    ),
    geometry=Geometry(sections=1),
    commands=StandardCommands(
        kelvin=KelvinRange(2700, 6500), writers=Writers(static_colour=BOUNDED_PICKER_WHOLE_COLOUR)
    ),
    status=StandardStatus(
        connect=status.connection_reads,
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        require_numeric_kelvin=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h6008", operations=RGB_SCENE_OPERATIONS),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EDITOR_ROUTE},
    palette=WHOLE_LIGHT_PALETTE,
    pacing=Pacing(byte_index_upload_interval=0.13),
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.COLOUR_MODE, Capability.COLOUR_TEMP: Read.COLOUR_MODE},
)
