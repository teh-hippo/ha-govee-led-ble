"""H66A0 TV backlight."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import StaticColour, VideoLayout, on_pages, or_as_tint, send_sections
from .effects import PALETTE
from .music import MUSIC
from .presets import TEMPLATES
from .video import BLANK_SCREEN_TIMERS

identity = product_identity(
    query="physical_ic_count", protocols=("1/1", "2/1"), optional=("wifi_firmware", "wifi_hardware")
)
grouped_templates = TEMPLATES


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    wifi = unit.wifi_firmware
    calibrate = unit.wifi_hardware.one_of("6.01.00") and wifi.below("1.00.22")
    white = via.kelvin(2700, 6500)
    lights = read.installed_lights(nominal=90)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(14, rgb=colour, white=white, brightness=via.relative_level)
    yield spec.settings(via.installation_diagram(1, 2, 3, 4), via.gradual, via.power_return_state)
    if calibrate:
        yield spec.actions(via.calibrate_white_balance)
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        MUSIC,
        via.scaled_music,
        sensitivity=(0, 99),
    )
    yield spec.video(
        ("movie", "game"),
        VideoLayout.FOUR_STYLE,
        edit=via.edit_fresh_video,
        sound=True,
        edges=via.edge_levels(preserve_pair=True),
        blank_screen=via.blank_screen(10, 300),
        blank_screen_timers=BLANK_SCREEN_TIMERS,
        border=True,
        contrast=True,
    )
    yield spec.sync(via.module, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.palettes(PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.grouped_meteors_layers, via.fixed_workshop_then_start)

    yield spec.reports(read.mode, read.camera_status, read.sections(4), read.video)
    if wifi.at_least("1.01.16"):
        yield spec.reports(read.calibrated)
