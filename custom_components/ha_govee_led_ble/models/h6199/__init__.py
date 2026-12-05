"""H6199 DreamView T1: a light strip behind a screen, with a camera that follows the picture."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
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
    Video,
    VideoMode,
    When,
)

_IC_COUNT = 15
_STANDARD = frozenset({(2, 1)})  # the standard command language; 3/1 and 4/1 are newer and take scene uploads
_NEWER = frozenset({(3, 1), (4, 1)})

_FOUR_PER_PAGE = StandardStatus(
    reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
    segment_group_size=4,
)
# Pages a lamp outside the standard language answers: colour only, asked with the colour mode selector it uses.
_COLOUR_ONLY = replace(_FOUR_PER_PAGE, segment_query="colour_segments", colour_mode_selector=1)

_UPLOADED_SCENES = Scenes("h6199", frozenset({0, 1}))
# Firmware without scene uploads runs these built-in scenes by their selector alone.
_SELECTOR_SCENES = Scenes("h6199", frozenset({0}), selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}))

_STANDARD_CAPS = frozenset(Cap) - {Cap.SEGMENT_COLOUR_TEMP}
_UPLOAD_CATEGORIES = frozenset({"effects", "advanced"})
_UPLOADS = {
    "caps": _STANDARD_CAPS,
    "status": _FOUR_PER_PAGE,
    "scenes": _UPLOADED_SCENES,
    "studio_categories": _UPLOAD_CATEGORIES,
}
_NO_UPLOADS = {
    "caps": _STANDARD_CAPS - {Cap.LAYERED},
    "status": _FOUR_PER_PAGE,
    "scenes": _SELECTOR_SCENES,
    "studio_categories": frozenset({"effects"}),
}
# Power is the one write every H6199 language shares.
_POWER_ONLY = {
    "caps": frozenset({Cap.POWER}),
    "status": _COLOUR_ONLY,
    "scenes": _SELECTOR_SCENES,
    "studio_categories": frozenset(),
}

_CONFIRM: dict[Cap, Evidence] = {
    Cap.POWER: Read.POWER,
    Cap.BRIGHTNESS: Read.BRIGHTNESS,
    # Whole-strip colour trusts the ACK, as on the H617A: page reads cost a second per change; the poll re-reads them.
    Cap.RGB: ACK,
    Cap.COLOUR_TEMP: ACK,
    Cap.SEGMENT_RGB: Read.SEGMENTS,
    Cap.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
    Cap.SCENE: Read.COLOUR_MODE,
    Cap.MUSIC: Read.COLOUR_MODE,
    Cap.DIY: Read.COLOUR_MODE,
    Cap.LAYERED: Read.COLOUR_MODE,
    Cap.VIDEO: Read.COLOUR_MODE,
}

MODEL = Model(
    sku="H6199",
    protocol_ids=frozenset({(1, 1), *_STANDARD, *_NEWER}),
    caps=_STANDARD_CAPS,
    confirm=_CONFIRM,
    commands=StandardCommands(segments=_IC_COUNT, kelvin=KelvinTable(2000, 9000)),
    status=_FOUR_PER_PAGE,
    music=Music(
        modes=(
            MusicMode("energetic", 0x05),
            MusicMode("rhythm", 0x03),
            MusicMode("spectrum", 0x04),
            MusicMode("rolling", 0x06),
        ),
        sensitivity_max=100,
        sensitivity_default=99,
    ),
    video=Video(modes=(VideoMode("movie", 0), VideoMode("game", 1))),
    default_effect_families=frozenset({"video"}),
    rules=(
        Rule(
            "scene uploads and the standard language: protocol 2/1 takes scene uploads from firmware 1.06.01 on "
            "hardware 1.x, or 1.07.02 on hardware 3.x except 3.04.x; 3/1 and 4/1 always do. Without a protocol ID "
            "the lamp is power only. Deviation: protocol 1/1 speaks its own language and is power only until that "
            "language is built",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", "2.00.00", _STANDARD),
                        When("1.07.02", "3.00.00", "3.04.00", _STANDARD),
                        When("1.07.02", "3.05.00", "4.00.00", _STANDARD),
                        When(protocol_ids=_NEWER),
                    ),
                    _UPLOADS,
                ),
                Case((When(protocol_ids=_STANDARD),), _NO_UPLOADS),
            ),
            otherwise=_POWER_ONLY,
        ),
    ),
    studio_categories=_UPLOAD_CATEGORIES,
)
