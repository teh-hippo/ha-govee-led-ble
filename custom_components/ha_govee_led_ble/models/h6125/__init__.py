"""H6125 LED Strip."""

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
from ..status import ColourMode, Connection, Read
from ..vocab import (
    MASKED_MUSIC_MODES,
    STANDARD_MUSIC_MODES,
    StaticColour,
    colour_from_section_pages,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
)
from .music import ORIGINAL, uploaded_effects
from .templates import templates

protocols = ("1/1", "1/2", "10/1", "10/2", "10/3")
name_chosen = True
connection = Connection(section_pages_report_static_appearance_in_any_mode=True)
# Tags that only the later controller uses.
_LATER_MODES = frozenset(
    {
        ColourMode.legacy_static,
        ColourMode.single_music,
        ColourMode.whole_static,
        ColourMode.styled_music,
        ColourMode.big_endian_static,
    }
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    early = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = not unit.name_chosen and not early
    standard = ten and segmented
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    layers = pair == "10/3" or fw.at_least("1.04.00") or (segmented and (ten or pair == "1/2"))
    shared_reader = segmented or pair == "10/3"
    levels = ten or ((early or pair is None) and extended)
    upload = via.strip_palette_upload if ten else via.early_upload_then_start
    white = via.kelvin(2000, 9000) if shared_reader else via.kelvin(2700, 6500)
    colour = StaticColour(
        send_section_rgb_and_kelvin if standard or extended else send_section_rgb,
        colour_from_section_pages_not_mode_0b if shared_reader else colour_from_section_pages,
        white_or_its_reported_rgb,
    )
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(6, 254) if unit.hardware_1x else via.percent,
        rgb=colour,
        white=white,
        confirm_white=Read.SEGMENTS if shared_reader else None,
    )
    yield spec.sections(15, rgb=colour, brightness=via.set_section_levels if levels else None)
    if pair is None and segmented:
        yield spec.settings(via.gradual(recover=False))
    else:
        yield spec.settings(via.gradual if standard or pair == "10/3" else via.early_gradual)
    if fw.at_least("1.04.00") or (segmented and pair in ("1/2", "10/2")):
        yield spec.scenes(unit.menu.scenes, via.layered_scenes(any_scene_format=extended))
    elif pair == "10/3" or (segmented and ten):
        yield spec.scenes(unit.menu.scenes, via.select_scene)
    elif segmented:
        yield spec.scenes(unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22), via.select_scene)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 15, 16, 21, 22), via.select_scene)
    uploaded_music = (
        (early and fw.at_least("1.07.00"))
        or (ten and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            ten
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    shared = standard or pair == "10/3"
    masked = early and segmented
    inline = STANDARD_MUSIC_MODES if shared else MASKED_MUSIC_MODES if masked else ORIGINAL
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if shared else via.masked_music if masked else via.early_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(combined=True), upload)
    if levels:
        yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    if layers:
        yield spec.design(unit.menu.layers(templates), via.workshop_then_start)
    yield spec.reports(read.mode if shared_reader else read.mode(unused=_LATER_MODES))
    if shared_reader:
        yield spec.reports(
            read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels)
        )


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6125"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
