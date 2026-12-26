"""H6097 TV Backlight 3 Lite."""

from collections.abc import Iterator

from ..identity import product_identity
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..vocab import StaticColour, VideoLayout, on_pages, or_as_tint, send_sections

identity = product_identity(query="physical_ic_count", protocols=("1/1", "2/1"))


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    colour = StaticColour(send_sections, on_pages, or_as_tint)
    white = via.kelvin(2000, 9000)
    lights = read.installed_lights(nominal=24)

    yield spec.layout(lights=lights)
    yield spec.light(power=via.power, brightness=via.percent, rgb=colour, white=white)
    yield spec.sections(
        14,
        rgb=colour,
        white=white,
        brightness=via.relative_level.together((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
    )
    yield spec.settings(
        via.camera_position("top", "bottom"), via.installation_diagram(1, 2, 3, 4), via.gradual, via.power_return_state
    )

    yield spec.scenes(unit.menu.scenes, via.select_or_upload)
    yield spec.music(
        unit.menu.rgbic(count_sets_speed=True, energetic_companion=True, companion_sensitivity_only=True),
        via.scaled_music(fountain_pieces=0),
        sensitivity=(0, 99),
    )
    yield spec.video(
        ("movie", "game"),
        VideoLayout.PICTURE_CAPTURE,
        edit=via.edit_fresh_video(retain_picture=True),
        sound=True,
        edges=via.edge_levels(preserve_pair=True),
        white_balance=True,
        blank_screen=via.blank_screen(10, 120),
        border=True,
    )
    yield spec.sync(via.module, max_members=7, same_brightness=True, movie_first=True)
    yield spec.design(
        unit.menu.palettes(combined=True, combined_speed_min=1, hide_music_rate=True), via.upload_then_start
    )
    yield spec.design(unit.menu.paint(lights), via.upload_then_start)
    yield spec.design(unit.menu.stock_layers, via.workshop_then_start)

    yield spec.reports(read.mode, read.camera_status, read.sections(4, colour=read.tint), read.video)
