"""H600B Govee Smart Bulb."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_SCENE_OPERATIONS,
    VERSION_READS,
    WHOLE_COLOUR,
    WHOLE_LIGHT_PALETTE,
    Capability,
    Clock,
    EffectKind,
    Geometry,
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

MODEL = Model(
    sku="H600B",
    experimental=True,
    confirmation_issue=881,
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
        }
    ),
    geometry=Geometry(sections=1),
    commands=StandardCommands(
        kelvin=KelvinRange(2700, 6500),
        writers=Writers(static_colour=WHOLE_COLOUR),
    ),
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h600b", operations=RGB_SCENE_OPERATIONS),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EDITOR_ROUTE},
    palette=WHOLE_LIGHT_PALETTE,
    pacing=Pacing(idle_release=1.5),
)
