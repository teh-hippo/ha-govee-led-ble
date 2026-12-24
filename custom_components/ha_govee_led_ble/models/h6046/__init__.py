"""H6046 TV light bars."""

from collections.abc import Iterator

from ..identity import product_identity
from ..music_routes import bar_music
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection

identity = product_identity(protocols=("1/1", "2/1", "2/2"))
connection = Connection(retained_palette=True)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    bars = spec.parts(left_bar=(1, 2, 3, 4, 5), right_bar=(6, 7, 8, 9, 10))
    white = via.kelvin(2000, 9000)

    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield bars.controls(
        power=via.bar_switch(left_bar=0, right_bar=4),
        rgb=via.fill_sections,
        brightness=via.set_section_levels,
        white=white,
    )
    yield spec.sections(10, rgb=via.rgb, brightness=via.relative_level, white=white.together(bars))
    yield spec.actions(via.swap_bars)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        bar_music(
            colour_targets=tuple(bars.members), rhythm_calm=True, beat_colours=(2, 8), rainbow_ring_colours=(6, 8)
        ),
        via.paired_music,
        sensitivity=(0, 99),
    )
    yield spec.design(unit.menu.palettes(combined=True, combined_speed_min=1), via.upload_then_start)

    yield spec.reports(read.switch_mask, read.sections(4, white_by=bars, replay_levels_through=100), read.plain_mode)
