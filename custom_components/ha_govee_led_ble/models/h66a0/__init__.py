"""H66A0 TV backlight."""

from collections.abc import Iterator

from ..identity import product_identity
from ..music_routes import camera_music
from ..product import Declaration, Operations, Reports, Specification, Unit

identity = product_identity(
    query="physical_ic_count", protocols=("1/1", "2/1"), optional=("wifi_firmware", "wifi_hardware")
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    wifi = unit.wifi_firmware
    calibrate = unit.wifi_hardware.one_of("6.01.00") and wifi.below("1.00.22")
    white = via.kelvin(2700, 6500)
    lights = read.installed_lights(nominal=90)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=via.rgb, white=white)
    yield spec.sections(14, rgb=via.rgb, white=white, brightness=via.relative_level)
    yield spec.settings(via.installation_diagram(1, 2, 3, 4), via.gradual, via.power_return_state)
    if calibrate:
        yield spec.actions(via.calibrate_and_wait(read.completion))
    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        camera_music(
            energetic=("auto", "specified"),
            painting=("single", "multi"),
            companion_sensitivity_only=True,
        ),
        via.scaled_music(fountain_pieces=0),
        sensitivity=(0, 99),
    )
    yield spec.video(
        ("movie", "game"),
        via.four_style,
        edit=via.edit_fresh_video,
        sound=via.sound_effects,
        edges=via.edge_levels(preserve_pair=True),
        blank_screen=via.blank_screen(10, 300),
        border=via.black_border,
        contrast=via.hdr_contrast,
    )
    yield spec.sync(via.module, max_members=10, same_brightness=True)
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.grouped_meteors_layers, via.fixed_workshop_then_start)

    yield spec.reports(read.mode, read.camera_status, read.sections(4), read.video)
    if wifi.at_least("1.01.16"):
        yield spec.reports(read.calibrated)
