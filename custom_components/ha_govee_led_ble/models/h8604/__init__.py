"""H8604 Smart AI Sync Box."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import (
    BACKLIGHT_PALETTE,
    STANDARD_MUSIC_MODES,
    StaticColour,
    VideoSettings,
    on_pages,
    or_as_tint,
    send_sections,
)
from .music import selector

identity = product_identity(
    query="physical_ic_count", protocols=("1/1", "2/1", "3/1"), optional=("wifi_firmware", "wifi_hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    hdr = unit.wifi_firmware.at_least("2.02.11") and unit.wifi_hardware.one_of("2.01.11")
    white = via.kelvin(2000, 9000)
    lights = read.installed_lights(nominal=90, physical_limit=32767)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(14, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return_state)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(STANDARD_MUSIC_MODES, selector, sensitivity=(0, 99))
    yield spec.video(
        ("movie",),
        hdmi=True,
        defaults=VideoSettings(whole_screen=True, saturation=100),
        enclosure=via.enclosure_light(brightness=range(1, 101), selections=range(1, 11), fallback=9),
        sound=True,
        edges=via.edge_levels(preserve_pair=True),
        blank_screen=via.blank_screen(30, 0, detection=1),
        border=True,
        sensitivity=True,
        calibration=True,
        saturation=hdr,
    )
    if hdr:
        yield spec.actions(via.calibrate_hdr)
    yield spec.sync(via.module, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.palettes(BACKLIGHT_PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(4), read.video)
