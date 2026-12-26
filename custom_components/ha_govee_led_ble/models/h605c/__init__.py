"""H605C TV Backlight T2."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import STANDARD_MUSIC_MODES, StaticColour, on_pages, or_as_tint, send_sections
from .video import WHITE_BALANCE_GAINS

identity = product_identity(
    query="physical_ic_count", protocols=("1/1",), optional=("wifi_firmware", "wifi_hardware"), listed_only=True
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    fw, wifi = unit.firmware, unit.wifi_firmware
    edges = fw.at_least("1.00.12") and wifi.at_least("1.00.08")
    whole = not edges and fw.at_least("1.00.09") and wifi.at_least("1.00.04") and unit.wifi_hardware.at_least("1.03.30")
    white = via.kelvin(2000, 9000)
    lights = read.installed_lights(nominal=100)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(14, rgb=colour, brightness=via.relative_level)
    yield spec.settings(via.camera_position("top", "bottom"), via.installation_diagram(1, 2, 3, 4), via.gradual)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(STANDARD_MUSIC_MODES, via.music, sensitivity=(0, 99))
    yield spec.video(
        ("movie", "game"),
        edit=via.edit_fresh_video,
        sound=True,
        edges=via.edge_levels if edges else None,
        brightness=whole,
        white_balance=True,
        white_balance_gains=WHITE_BALANCE_GAINS,
        blank_screen=via.blank_screen(10, 120) if wifi.at_least("1.00.08") else None,
        regions=3 if fw.at_least("1.00.15") and wifi.at_least("1.00.09") else 2,
    )
    yield spec.sync(via.controller, max_members=5, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(combined=True, combined_speed_min=1, hide_music_rate=True), via.upload_then_start
    )
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.stock_layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.camera_status, read.sections(4, colour=read.refill), read.video)
