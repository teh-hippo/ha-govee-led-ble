"""H6053 Flow light bars."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection
from .colour import static_colour, written_kelvin
from .effects import PALETTE
from .music import early_selector, music

identity = product_identity(protocols=("1/1", "2/1"))
connection = Connection(part_poll=Clock.EVERY_POLL)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    split = unit.firmware.at_least("1.00.12") and unit.hardware.at_least("1.00.00")
    early = unit.protocol == "1/1"
    bars = (
        spec.parts(left_bar=(1, 2, 3, 4, 5, 6), right_bar=(7, 8, 9, 10, 11, 12))
        if split
        else spec.parts(left_bar=(1,), right_bar=(2,))
    )
    white = via.kelvin(2200, 6500)
    rgb = via.rgb if split else via.rgb.using(static_colour)

    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254) if early else via.percent,
        rgb=rgb,
        white=white,
    )
    yield bars.controls(
        power=via.bar_switch(left_bar=0, right_bar=4), rgb=via.fill_sections, brightness=via.part_level, white=white
    )
    if split:
        yield spec.sections(12, rgb=via.rgb, brightness=via.relative_level, white=white.together(bars))
    else:
        yield spec.sections(2, rgb=rgb, white=white)
    yield spec.actions(via.swap_bars)
    if unit.firmware.at_least("1.01.00"):
        yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    else:
        yield spec.scenes(unit.menu.scenes.only(4, 7, 9, 10, 13, 15, 16, 21, 22, 24, 29, 30), via.select_scene)
    yield spec.music(
        music(extended=not unit.listed or unit.firmware.at_least("1.08.00"), early=early),
        via.paired_music.using(early_selector) if early else via.paired_music,
        sensitivity=(0, 99),
    )
    yield spec.sync(via.module, max_members=5, same_brightness=True, music_group=True)
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.early_upload_then_start if early else via.upload_then_start,
    )

    yield spec.reports(
        read.switch_mask,
        read.sections(4, white_by=bars, replay_levels_through=100) if split else read.paired_colour(written_kelvin),
        read.mode,
    )
