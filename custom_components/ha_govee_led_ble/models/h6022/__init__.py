"""H6022 whole-lamp declaration."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MATRIX_SCENE,
    MUSIC_PALETTE,
    PICKER_WHOLE_COLOUR,
    VERSION_READS,
    Capability,
    Clock,
    CompactMusic,
    ConnectRead,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    SceneOperation,
    Scenes,
    StandardCommands,
    StandardStatus,
    Writers,
    replace,
)


def _preset(slug: str, **settings: int) -> MusicMode:
    return MusicMode(
        slug,
        CompactMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, settings),
        colour_modes=(),
        default_colour_mode=None,
    )


_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)
_VERTICAL = (PaletteSubstyle(13, "up", "Up"), PaletteSubstyle(14, "down", "Down"))

MODEL = Model(
    sku="H6022",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(2, 2)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.MUSIC,
            Capability.SCENE,
        }
    ),
    geometry=Geometry(sections=1),
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.DRAWING: replace(EDITOR_ROUTE, encoding="coordinates", upload_reply="prefix_status"),
    },
    palette=PaletteSpec(
        families=(
            PaletteFamily(5, "breath", "Breath", _DEFAULT, supports_multi=False),
            PaletteFamily(0, "gradual", "Gradual", _DEFAULT, supports_multi=False, palette_min=2),
            PaletteFamily(15, "fire", "Fire", _DEFAULT, supports_multi=False),
            PaletteFamily(9, "stream", "Stream", _DEFAULT, supports_multi=False, palette_min=2, speed_min=0),
            PaletteFamily(14, "fantasy", "Fantasy", _VERTICAL, supports_multi=False, speed_min=0),
            PaletteFamily(
                82,
                "colour_wall",
                "Colour wall",
                (*_VERTICAL, PaletteSubstyle(57, "two_way", "Two-way"), PaletteSubstyle(58, "random", "Random")),
                supports_multi=False,
                speed_min=0,
            ),
            PaletteFamily(83, "shimmer", "Shimmer", _DEFAULT, supports_multi=False),
        )
    ),
    scenes=Scenes(
        "h6022",
        operations=frozenset(
            {
                SceneOperation.PLAIN,
                SceneOperation.PALETTE,
                SceneOperation.LAYERED_ORIGINAL,
                SceneOperation.LAYERED_VERSIONED,
                SceneOperation.NATIVE,
            }
        ),
        native_upload=MATRIX_SCENE,
    ),
    commands=StandardCommands(
        kelvin=KelvinRange(2700, 6500), kelvin_direct_rgb=(0, 0, 0), writers=Writers(static_colour=PICKER_WHOLE_COLOUR)
    ),
    music=Music(
        body_format="compact",
        modes=(
            _preset("energetic", style=1),
            _preset("rhythm", style=1),
            _preset("spectrum", gradient=1),
            _preset("rolling", gradient=1, direction=0),
            _preset("separation", gradient=1),
            _preset("hopping", gradient=0, companion=25),
            _preset("fountain", gradient=1, direction=0),
            _preset("meteor", direction=0),
        ),
    ),
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads, ConnectRead(Read.GRADUAL, optional=True)),
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
)
