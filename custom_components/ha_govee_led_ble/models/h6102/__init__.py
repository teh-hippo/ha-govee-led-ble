"""H6102 RGBIC TV strip."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import EARLY_STRIP_FOUR_COLOURS, EARLY_STRIP_PALETTE
from .music import retained_selector

identity = product_identity(
    protocols=("1/1", "1/2", "10/1", "10/2"),
    configured_fallback=("h6102_app_firmware", "h6102_app_hardware", "h6102_pact"),
    synthetic_hardware_before="1.01.20",
    protocol_names=("ihoment_", "Govee_", "Minger_", "GBK_"),
)
connection = Connection(pacing=Pacing(byte_index_upload_interval=0.12))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    early = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = unit.listed and not early
    standard = ten and segmented
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    layers = fw.at_least("1.04.00") or (segmented and (ten or pair == "1/2"))
    levels = standard or extended
    upload = (
        via.strip_palette_upload
        if standard
        else via.early_upload_then_start
        if segmented
        else via.early_upload_then_start(numbered=True)
    )
    white = via.kelvin(2000, 9000)
    colour = via.rgb if levels else via.masked_rgb if segmented else via.early_colour
    lights = 60

    yield spec.layout(lights=lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent if segmented and not unit.first_board else via.scaled(20, 254),
        rgb=colour,
        white=white,
    )
    if segmented:
        yield spec.sections(15, rgb=colour, brightness=via.relative_level if levels else None)
        yield spec.settings(via.early_gradual if early else via.gradual)
    if fw.at_least("1.01.20") and hw.at_least("1.00.02"):
        yield spec.settings(via.current_limit)
    if fw.at_least("1.04.00") or (segmented and pair in ("1/2", "10/2")):
        yield spec.scenes(unit.menu.scenes, via.layered_scenes(versioned=extended))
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
    oldest_music = via.plain_music(keeps_setting=True).using(retained_selector)
    yield spec.music(
        unit.menu.strip_programmes(uploaded=uploaded_music),
        via.music if standard else via.masked_music if segmented else oldest_music,
        sensitivity=(0, 99) if segmented else None,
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
        yield spec.design(unit.menu.layer_presets, via.workshop_then_start)
    if segmented:
        yield spec.reports(
            read.strip_mode(True), read.sections(3 if levels else 4, colour=read.tint, colour_only=not levels)
        )
    else:
        yield spec.reports(read.mode, read.flagged_colour, read.legacy_scene)
