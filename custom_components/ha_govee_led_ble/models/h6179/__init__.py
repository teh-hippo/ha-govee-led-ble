"""H6179 RGB TV Backlight."""

from .. import status
from ..vocab import (
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    RGB_MUSIC,
    VERSION_READS,
    WHOLE_BASIC_FAMILIES,
    WHOLE_COLOUR,
    WHOLE_MUSIC,
    BrightnessRegister,
    Capability,
    Clock,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    PaletteSpec,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Scenes,
    StandardCommands,
    StandardStatus,
    WholeColourLayout,
    Writers,
)

_BRIGHTNESS = BrightnessRegister(20, 254)

MODEL = Model(
    sku="H6179",
    protocol_ids=frozenset({ProtocolId(1, 1)}),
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
    commands=StandardCommands(
        brightness=_BRIGHTNESS.to_wire,
        brightness_reply=_BRIGHTNESS.from_wire,
        kelvin=KelvinRange(2000, 9000),
        writers=Writers(
            brightness=EARLY_COMMANDS.brightness,
            static_colour=WHOLE_COLOUR,
            music_selector=WHOLE_MUSIC,
        ),
    ),
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        mode_colour_layout=WholeColourLayout.SIGNED_KELVIN,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=RGB_MUSIC,
    scenes=Scenes("h6179", uploads=False, selector_codes=frozenset({4, 5, 7, 8, 9, 10, 16})),
    effects={EffectKind.PALETTE: EARLY_EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EARLY_EDITOR_ROUTE},
    palette=PaletteSpec(
        families=WHOLE_BASIC_FAMILIES,
        basic_speed_min=0,
        combined_speed_min=0,
    ),
    controls=frozenset({Control.CURRENT_LIMIT}),
    experimental=True,
    confirmation_issue=448,
)
