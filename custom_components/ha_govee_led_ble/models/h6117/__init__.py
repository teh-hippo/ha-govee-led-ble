"""H6117 strip."""

from collections.abc import Iterator

from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    Rejected,
    RejectReason,
    listed_rules,
    name_form,
    unnamed,
)
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import ColourMode, Connection, Pacing
from ..vocab import (
    EARLY_STRIP_PALETTE,
    MASKED_MUSIC_MODES,
    PLAIN_MUSIC_MODES,
    STANDARD_MUSIC_MODES,
    StaticColour,
    colour_from_section_pages,
    colour_from_section_pages_not_mode_0b,
    flagged,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole_early,
    white_or_its_reported_rgb,
)
from .music import uploaded_effects
from .templates import templates

protocols = ("1/1", "1/2", "2/1", "2/2", "3/1")
name_chosen = True
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.12, identity_interval=0.12))
# Tags that only the later controller uses.
_LATER_MODES = frozenset({ColourMode.early_music, ColourMode.styled_music, ColourMode.big_endian_static})


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    early = pair in ("1/1", "1/2")
    shared_reader = hw.at_least("1.00.02")
    segmented = shared_reader or fw.at_least("1.03.18")
    later = pair in ("2/1", "2/2", "3/1")
    levels = shared_reader and (later or fw.at_least("1.06.00"))
    layers = shared_reader and (later or fw.at_least("1.04.00"))
    upload = via.strip_palette_upload if later else via.early_upload_then_start
    white = via.kelvin(2000, 9000)
    if shared_reader or segmented:
        reads = colour_from_section_pages_not_mode_0b if shared_reader else colour_from_section_pages
        colour = StaticColour(
            send_section_rgb_and_kelvin if shared_reader and fw.at_least("1.06.00") else send_section_rgb,
            reads,
            white_or_its_reported_rgb,
        )
    else:
        colour = StaticColour(send_whole_early, flagged, white_or_its_reported_rgb)
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power, brightness=via.scaled(6, 254) if unit.hardware_1x else via.percent, rgb=colour, white=white
    )
    if segmented:
        yield spec.sections(15, rgb=colour, brightness=via.set_section_levels if levels else None)
        yield spec.settings(via.gradual(recover=shared_reader))
    if shared_reader and pair == "3/1":
        yield spec.settings(via.power_return(readable=False))
    if shared_reader and fw.at_least("1.04.00"):
        yield spec.scenes(
            unit.menu.scenes,
            via.select_or_upload if fw.at_least("1.06.00") else via.layered_scenes(any_scene_format=False),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(
                *((0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22) if shared_reader else (0, 1, 4, 5, 7, 8, 9, 15))
            ),
            via.select_scene,
        )
    uploaded_music = (
        (early and fw.at_least("1.07.00") and shared_reader)
        or (later and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            later
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    inline = (
        MASKED_MUSIC_MODES
        if shared_reader and early
        else (STANDARD_MUSIC_MODES if shared_reader and later else PLAIN_MUSIC_MODES)
    )
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.masked_music if shared_reader and early else via.music if shared_reader and later else via.plain_music,
        sensitivity=(0, 99),
    )
    palettes = (
        unit.menu.palettes(combined=True)
        if shared_reader
        else unit.menu.palettes(EARLY_STRIP_PALETTE, combined=fw.at_least("1.02.03"))
    )
    yield spec.design(palettes, upload)
    if levels:
        yield spec.design(unit.menu.paint(lights), via.upload_then_start(default=800))
    if layers:
        yield spec.design(unit.menu.layers(templates), via.workshop_then_start)
    yield spec.reports(read.mode if shared_reader else read.mode(unused=_LATER_MODES))
    if not shared_reader and segmented:
        yield spec.reports(read.sections(4, colour_only=True))
    elif shared_reader:
        report = read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels)
        yield spec.reports(report)


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6117"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
