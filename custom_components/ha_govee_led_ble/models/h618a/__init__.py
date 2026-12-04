"""H618A RGBIC Strip Lights."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
from ...protocol.writers.effect_bodies import SceneGeometry
from ..vocab import (
    ACK,
    Cap,
    Case,
    Evidence,
    Model,
    Music,
    MusicMode,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
)

_IC_COUNT = 15
_SCENE_FORMAT_1 = Scenes("h618a", frozenset({0, 1}), SceneGeometry(physical_ic_count=_IC_COUNT, v0=False))
_SCENE_FORMAT_0 = Scenes("h618a", frozenset({0}), SceneGeometry(physical_ic_count=_IC_COUNT, v0=True))

# Segment read-back layouts. During scenes and music the pages report the static colours the strip returns to.
_THREE_PER_PAGE = StandardStatus(
    reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
    segment_group_size=3,
    retained_palette=True,
    colour_mode_selector=1,
)
_FOUR_PER_PAGE = replace(_THREE_PER_PAGE, segment_group_size=4)
_COLOUR_ONLY = replace(_FOUR_PER_PAGE, segment_query="colour_segments")

_CONFIRM: dict[Cap, Evidence] = {
    Cap.POWER: Read.POWER,
    Cap.BRIGHTNESS: Read.BRIGHTNESS,
    # Whole-strip colour trusts the ACK, as on the H617A: page reads cost a second per change; the poll re-reads them.
    Cap.RGB: ACK,
    Cap.COLOUR_TEMP: ACK,
    Cap.SEGMENT_RGB: Read.SEGMENTS,
    Cap.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
    Cap.SEGMENT_COLOUR_TEMP: Read.SEGMENTS,
    Cap.SCENE: Read.COLOUR_MODE,
    Cap.MUSIC: Read.COLOUR_MODE,
    Cap.DIY: Read.COLOUR_MODE,
    Cap.LAYERED: Read.COLOUR_MODE,
}

_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"

MODEL = Model(
    sku="H618A",
    protocol_ids=frozenset({(2, 1), (3, 1)}),  # spoken the same way
    caps=frozenset(Cap),
    confirm=_CONFIRM,
    commands=StandardCommands(segments=_IC_COUNT, kelvin=KelvinTable(2000, 9000)),
    status=_THREE_PER_PAGE,
    # Default companion bodies are observed presets, not values calculated from segments or IC counts.
    music=Music(
        modes=(
            MusicMode("energetic", 0x05),
            MusicMode("rhythm", 0x03),
            MusicMode("spectrum", 0x04),
            MusicMode("rolling", 0x06),
            MusicMode("separation", 0x32, bytes.fromhex(f"32{_PALETTE}0300610000000000")),
            MusicMode(
                "hopping", 0x33, bytes.fromhex(f"33{_PALETTE}01010119620103020600000000000000000000000000000000")
            ),
            MusicMode("piano_keys", 0x34, bytes.fromhex(f"34{_PALETTE}000b0a0405000000")),
            MusicMode("fountain", 0x35, bytes.fromhex(f"35{_PALETTE}0101035000000000")),
            MusicMode("day_and_night", 0x37, bytes.fromhex(f"37{_PALETTE}070a000000000000")),
            MusicMode("bloom", 0x30, bytes.fromhex(f"30{_PALETTE}0a50000000000000")),
            MusicMode("shiny", 0x31, bytes.fromhex(f"31{_PALETTE}05640a0000000000")),
        )
    ),
    rules=(
        Rule(
            "segment read-back: brightness and colour three per page at firmware 1.06.00 and hardware 1.00.02 or "
            "later, else colour only four per page. Deviation: protocol 3/1 on hardware 3.00.00 or later gives "
            "brightness and colour four per page (an H618A on 3/1, hardware 3.08.01, firmware 1.00.11)",
            cases=(
                Case((When("1.06.00", "1.00.02"),), {"status": _THREE_PER_PAGE, "confirm": _CONFIRM}),
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({(3, 1)})),),
                    {"status": _FOUR_PER_PAGE, "confirm": _CONFIRM},
                ),
            ),
            # Colour-only pages carry no brightness, so segment brightness trusts the ACK.
            otherwise={"status": _COLOUR_ONLY, "confirm": {**_CONFIRM, Cap.SEGMENT_BRIGHTNESS: ACK}},
        ),
        Rule(
            "scene format 1 and full scene layer options: firmware at least 1.06.00 and hardware at least 1.00.02",
            cases=(Case((When("1.06.00", "1.00.02"),), {"scenes": _SCENE_FORMAT_1}),),
            otherwise={"scenes": _SCENE_FORMAT_0},
        ),
    ),
    studio_categories=frozenset({"effects", "multi_layered", "advanced"}),
    confirmation_issue=690,
)
