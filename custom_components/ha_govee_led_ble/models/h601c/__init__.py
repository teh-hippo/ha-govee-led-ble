"""H601C Recessed Downlight."""

from ..vocab import (
    COLOUR_MODE_1,
    DIY_ROUTE,
    STATE_READS,
    VERSION_READS,
    WHOLE_COLOUR,
    WHOLE_LIGHT_PALETTE,
    Capability,
    Clock,
    EffectKind,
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
    replace,
)

_PALETTE_ROUTE = replace(DIY_ROUTE, destination_range=(1, 240))

MODEL = Model(
    sku="H601C",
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
    commands=StandardCommands(
        segments=1,
        kelvin=KelvinRange(2700, 6500),
        writers=Writers(static_colour=WHOLE_COLOUR),
    ),
    status=StandardStatus(
        connect=(*VERSION_READS, *STATE_READS),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        queries=Queries(colour_mode=COLOUR_MODE_1),
    ),
    scenes=Scenes("h601c"),
    effects={EffectKind.PALETTE: _PALETTE_ROUTE, EffectKind.PALETTE_COMBINED: _PALETTE_ROUTE},
    palette=WHOLE_LIGHT_PALETTE,
    pacing=Pacing(idle_release=1.5),
)
