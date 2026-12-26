"""H6020 Table Lamp 2 Pro x Sound by JBL."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Read
from ..vocab import INDIVIDUAL_SWITCHES, on_pages, or_as_tint, send_sections, swatch_as_white
from .drawing import DRAWING
from .effects import NATIVE
from .motion import MOTION
from .music import EARLY_MUSIC, MUSIC
from .status import OWN_PROTOCOL, combined_query

identity = product_identity(protocols=("1/1", "1/2", "1/3"), versions=())
connection = Connection(bulk_connect=(Read.TOUCH_KEY, "section_chunk"), bulk_query=combined_query)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2700, 6500, palette_aliases=True)
    colour = swatch_as_white(send_sections, white.kelvin, read=on_pages, agrees=or_as_tint)

    yield OWN_PROTOCOL
    yield spec.layout(lights=250)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    if unit.listed:
        yield spec.part("top", 0, power=via.part_switch)
        yield spec.part("base", 1, power=via.part_switch)
        yield INDIVIDUAL_SWITCHES
        yield spec.settings(
            via.device_switch("bluetooth_speaker", 6, then_on=2),
            via.device_switch("speaker_pairing", 2),
            via.device_switch("pairing_sound", 3),
            via.device_switch("pairing_effect", 4),
            via.device_switch("energy_saving", 7),
        )
        if unit.firmware.at_least("1.00.25"):
            yield spec.settings(via.device_switch("indicator_light", 8))
        if unit.firmware.at_least("1.00.39"):
            yield spec.settings(via.device_switch("touch_wake", 11))
        yield spec.actions(via.disconnect_speaker)
    yield spec.sections(6, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual)
    if unit.protocol == "1/3":
        yield spec.settings(via.device_switch("touch_key", 10))
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(MUSIC if unit.firmware.at_least("1.00.25") else EARLY_MUSIC, sensitivity=(0, 99))
    yield spec.sync(via.module, max_members=10, same_brightness=True, music_group=True)
    yield spec.design(unit.menu.drawing(editor=DRAWING), via.upload_then_start("a4"))
    yield spec.design(unit.menu.spatial(NATIVE, editor=MOTION), via.upload_then_start("a3"))

    yield spec.paged_presets(limit=9)
    yield spec.reports(read.mode, read.sections(3, colour=read.retain), read.external_music)
