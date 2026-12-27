"""H6127 RGBIC strip."""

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
    EARLY_STRIP_FOUR_COLOURS,
    EARLY_STRIP_PALETTE,
    MASKED_MUSIC_MODES,
    PLAIN_MUSIC_MODES,
    STANDARD_MUSIC_MODES,
    StaticColour,
    colour_from_mode_reply_not_mode_0b,
    colour_from_section_pages_not_mode_0b,
    flagged,
    normal_layers,
    rgbic_layers,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole_early,
    white_or_its_reported_rgb,
)
from .music import uploaded_effects

protocols = ("1/1", "1/2", "10/1", "10/2", "10/3")
name_chosen = True
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.12))
# Tags that only the later controller uses.
_LATER_MODES = frozenset(
    {ColourMode.single_music, ColourMode.early_music, ColourMode.styled_music, ColourMode.big_endian_static}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    early = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = not unit.name_chosen and not early
    standard = pair == "10/3" or (ten and segmented)
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    layers = fw.at_least("1.04.00") or (segmented and (ten or pair == "1/2"))
    shared_reader = segmented or pair == "10/3"
    levels = (ten and segmented) or extended
    upload = via.strip_palette_upload if ten else via.early_upload_then_start
    white = via.kelvin(2000, 9000) if segmented else via.kelvin(2700, 6500)
    colour = StaticColour(
        send_section_rgb_and_kelvin if levels else send_section_rgb if segmented else send_whole_early,
        colour_from_section_pages_not_mode_0b
        if segmented
        else colour_from_mode_reply_not_mode_0b
        if shared_reader
        else flagged,
        white_or_its_reported_rgb,
    )
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(6, 254) if unit.hardware_1x else via.percent,
        rgb=colour,
        white=white,
    )
    if segmented:
        yield spec.sections(15, rgb=colour, brightness=via.set_section_levels if levels else None)
    if pair == "10/3" or (segmented and not unit.name_chosen):
        yield spec.settings(via.early_gradual if early else via.gradual)
    if fw.at_least("1.04.00") or (segmented and pair in ("1/2", "10/2")):
        yield spec.scenes(unit.menu.scenes, via.layered_scenes(any_scene_format=extended))
    else:
        yield spec.scenes(
            unit.menu.scenes.only(
                *((0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22) if segmented else (0, 1, 4, 5, 7, 8, 9, 15))
            ),
            via.select_scene,
        )
    uploaded_music = (
        (early and fw.at_least("1.07.00"))
        or (ten and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            ten
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    inline = STANDARD_MUSIC_MODES if standard else MASKED_MUSIC_MODES if segmented else PLAIN_MUSIC_MODES
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if standard else via.masked_music if segmented else via.plain_music,
        sensitivity=(0, 99),
    )
    palettes = (
        unit.menu.palettes(combined=True)
        if segmented
        else unit.menu.palettes(EARLY_STRIP_PALETTE, combined=True)
        if fw.at_least("1.01.20")
        else unit.menu.palettes(EARLY_STRIP_FOUR_COLOURS)
    )
    yield spec.design(palettes, upload)
    if levels:
        yield spec.design(unit.menu.paint(lights), via.upload_then_start(default=800))
    if layers:
        yield spec.design(unit.menu.layers(normal_layers if pair == "1/1" else rgbic_layers), via.workshop_then_start)
    if segmented:
        yield spec.reports(
            read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels)
        )
    yield spec.reports(read.mode if shared_reader else read.mode(unused=_LATER_MODES))


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6127"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
