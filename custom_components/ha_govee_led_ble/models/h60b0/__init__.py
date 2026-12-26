"""H60B0 top, side and independent white light."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Clock, Connection, Read
from ..vocab import StaticColour, on_pages, or_as_tint, send_whole
from .music import MUSIC
from .presets import PRESETS
from .sources import OWN_PROTOCOL, PARTS, PARTS_WITH_EXCHANGE, SECTION_FADES, WHOLE_FADES

identity = product_identity(protocols=("1/1", "1/2", "1/3"), versions=())
connection = Connection(
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS, "source_parts", "source_mode"), part_poll=Clock.STATE
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    if not unit.listed:
        yield spec.light(power=via.power, brightness=via.percent)
        return
    yield spec.reports(read.mode(flagged=False))
    yield OWN_PROTOCOL
    white = via.kelvin(2700, 6500)
    colour = StaticColour(send_whole, on_pages, or_as_tint)

    yield spec.light(
        power=via.power,
        brightness=via.percent,
        rgb=colour,
        white=white,
        confirm_rgb=Read.SEGMENTS,
        confirm_white=Read.SEGMENTS,
    )
    yield spec.parts(top=(9,), side=tuple(range(1, 9))).controls(
        power=via.part_switch(top=1, side=2), rgb=via.fill_sections, white=white, brightness=via.set_section_levels
    )
    yield spec.part("bottom", 3, power=via.part_switch, brightness=via.set_section_levels, white=white)
    yield spec.sections(
        9,
        rgb=colour,
        white=white,
        brightness=via.relative_level,
    )
    yield spec.settings(via.power_return)

    yield spec.scenes(unit.menu.scenes, via.select_or_compose)
    yield spec.music(MUSIC, via.counted_palette, sensitivity=(0, 99))
    yield spec.sync(via.module, max_members=5, same_brightness=True, music_group=True)
    if unit.protocol == "1/3":
        yield SECTION_FADES
        yield spec.design(unit.menu.section_fade, via.upload_then_start)
    else:
        yield WHOLE_FADES
        yield spec.design(unit.menu.ripple_compose, via.upload_then_scene(fixed=510))
        yield spec.design(unit.menu.source_fade, via.upload_then_start)
    yield PARTS_WITH_EXCHANGE if unit.protocol == "1/1" else PARTS
    yield PRESETS
    yield spec.reports(read.sections(4))
