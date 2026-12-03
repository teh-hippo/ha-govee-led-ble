"""H617A LED Strip."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
from ..vocab import (
    ACK,
    Cap,
    Match,
    Model,
    Music,
    MusicMode,
    Read,
    Revision,
    SceneGeometry,
    Scenes,
    StandardCommands,
    StandardStatus,
)

# Scenes need fitting to the strip's 15 ICs on every revision; older revisions also use the v0 layer format.
_SCENES = Scenes("h617a", frozenset({0, 1}), SceneGeometry(physical_ic_count=15, v0=False))
_V0_SCENES = replace(_SCENES, geometry=SceneGeometry(physical_ic_count=15, v0=True))
_LEGACY_SCENES = replace(_V0_SCENES, command_versions=frozenset({0}))

_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"

MODEL = Model(
    sku="H617A",
    schema="h617a",
    caps=frozenset(Cap),
    confirm={
        Cap.POWER: Read.POWER,
        Cap.BRIGHTNESS: Read.BRIGHTNESS,
        # Whole-strip colour trusts the ACK: five page reads cost a second per change; the poll re-reads them.
        Cap.RGB: ACK,
        Cap.COLOR_TEMP: ACK,
        Cap.SEGMENT_RGB: Read.SEGMENTS,
        Cap.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
        Cap.SEGMENT_COLOR_TEMP: Read.SEGMENTS,
        Cap.SCENE: Read.COLOUR_MODE,
        Cap.MUSIC: Read.COLOUR_MODE,
        Cap.DIY: Read.COLOUR_MODE,
        Cap.LAYERED: Read.COLOUR_MODE,
    },
    commands=StandardCommands(segments=15, kelvin=KelvinTable(2000, 9000)),
    # Fifteen segments read back through five explicit aa a5 query groups of three. Segment writes ACK
    # normally but do not publish updated groups without those queries. During scenes and music the
    # pages still report the static colours the strip returns to.
    status=StandardStatus(
        reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
        segment_group_size=3,
        retained_palette=True,
    ),
    scenes=_SCENES,
    # Default companion bodies are observed presets, not values calculated from segments or IC counts.
    music=Music(
        modes=(
            MusicMode("energetic", 0x05),
            MusicMode("rhythm", 0x03),
            MusicMode("spectrum", 0x04),
            MusicMode("rolling", 0x06),
            MusicMode(
                "separation", 0x32, bytes.fromhex("3205ff7f00ff0000ffff000000ff00ff0001015e0000000000000000000000")
            ),
            MusicMode(
                "hopping",
                0x33,
                bytes.fromhex(f"33{_PALETTE}ff000032620103020600000000000000000000000000000000"),
            ),
            MusicMode("piano_keys", 0x34, bytes.fromhex(f"34{_PALETTE}000f0a0407000000")),
            MusicMode("fountain", 0x35, bytes.fromhex(f"35{_PALETTE}0001055000000000")),
            MusicMode("day_and_night", 0x37, bytes.fromhex(f"37{_PALETTE}010a000000000000")),
            MusicMode("bloom", 0x30, bytes.fromhex(f"30{_PALETTE}0a50000000000000")),
            MusicMode("shiny", 0x31, bytes.fromhex("3105ff0000ff7f00ffff0000ff000000ff05640a0000000000000000000000")),
        )
    ),
    revisions=(
        Revision("modern", Match(fw=("1.06.00", None), hw=("1.00.03", None))),
        Revision("hw102", Match(fw=("1.06.00", None), hw=("1.00.02", "1.00.03")), scenes=_V0_SCENES),
        Revision("legacy", Match(identified=True), scenes=_LEGACY_SCENES),
        Revision("pending", Match(), scenes=_LEGACY_SCENES),
    ),
    studio_categories=frozenset({"effects", "multi_layered", "advanced"}),
    confirmation_issue=443,
)
