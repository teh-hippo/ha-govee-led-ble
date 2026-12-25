"""H8604 Smart AI Sync Box."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import VideoSettings
from .music import selector

identity = product_identity(
    query="physical_ic_count", protocols=("1/1", "2/1", "3/1"), optional=("wifi_firmware", "wifi_hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    hdr = unit.wifi_firmware.at_least("2.02.11") and unit.wifi_hardware.one_of("2.01.11")
    white = via.kelvin(2000, 9000)
    lights = read.installed_lights(nominal=90, physical_limit=32767)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(14, rgb=via.rgb, brightness=via.relative_level)
    yield spec.settings(via.gradual, via.power_return_state, via.hdmi_input)

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(unit.menu.strip_programmes, via.hdmi_music, sensitivity=(0, 99), selector=selector)
    yield spec.video(
        ("movie",),
        via.hdmi,
        defaults=VideoSettings(whole_screen=True, saturation=100),
        enclosure=via.enclosure_light(brightness=range(1, 101), selections=range(1, 11), fallback=9),
        sound=via.sound_effects,
        edges=via.edge_levels(preserve_pair=True),
        blank_screen=via.blank_screen(30, 0, detection=1),
        border=via.black_border,
        sensitivity=via.video_sensitivity,
        calibration=via.hdr_calibration if hdr else via.colour_calibration,
        saturation=via.independent_saturation if hdr else None,
    )
    if hdr:
        yield spec.actions(via.calibrate_hdr)
    yield spec.sync(via.module, max_members=10, same_brightness=True)
    yield spec.design(
        unit.menu.palettes(combined=True, combined_speed_min=1, hide_music_rate=True), via.upload_then_start
    )
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.stock_layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.sections(4), read.video, read.hdmi_input, read.enclosure_light)
