"""Studio editors with their matching upload and selector routes."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing, Read
from custom_components.ha_govee_led_ble.models.vocab import (
    LONG_STRIP_LIGHTS,
    MUSIC_PALETTE,
    MusicMode,
    Span,
    day_and_night,
    fountain,
    hopping,
    piano_keys,
    sensitivity_alone,
    separation,
)
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.lamps import HRGBIC, choices
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import BLANK_LAYER, twinkles
from tests.lamps.music import BLOOM, ENERGETIC_WITH_PALETTE, SHINY, STANDARD_MUSIC_MODES, strip_music

FOUNTAIN_DIRECTIONS = ("clockwise", "counterclockwise", "two_way")

DIY_SLOTS = (1, 240)


def _forest_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 11836 for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing Forest test catalogue")


_FOREST = _forest_menu()
_COMPACT_MUSIC = choices.music("meteor", start=None).programmes
_COUNTED_MUSIC = choices.music("combined", start=None).programmes
_ACCUMULATION = choices.editor("accumulation")


def _piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP_LIGHTS:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP_LIGHTS else 10
    return piano_keys(lights, keys=keys, gradient=False, speed=speed, palette=MUSIC_PALETTE, colours=(1, 8))


def _day_and_night(lights: int) -> MusicMode:
    """The piece count is fixed by the strip and sets the starting speed, which alone can be changed."""
    pieces = max(1, (lights * 7 + 49) // 50 if lights >= LONG_STRIP_LIGHTS else lights // 2)
    most = (lights + 4) // 5 if lights >= LONG_STRIP_LIGHTS else lights // 2
    fastest = min(max(1, most), 50)
    speed = Span(1, fastest, min(pieces, fastest))
    return day_and_night(pieces, count=None, speed=speed, gradient=False, palette=MUSIC_PALETTE, colours=(1, 8))


def _music_by_speed(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        *sensitivity_alone(ENERGETIC_WITH_PALETTE),
        *inline,
        *sensitivity_alone(
            separation(lights, point=Span(1, 5, 3), gradient=False, palette=MUSIC_PALETTE, colours=(1, 8)),
            hopping(lights, background=None, brightness=Span(0, 50, 25), palette=MUSIC_PALETTE, colours=(1, 8)),
            _piano_keys(lights),
            fountain(
                lights,
                fewest_pieces=1,
                direction="two_way",
                palette=MUSIC_PALETTE,
                directions=FOUNTAIN_DIRECTIONS,
                colours=(1, 8),
                direction_labels={"two_way": "Two-way"},
            ),
            _day_and_night(lights),
            BLOOM,
            SHINY,
        ),
    )


def _studio(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        15,
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.scenes(
        _FOREST,
        via.select_or_upload if unit.firmware.at_least("1.06.00") else via.layered_scenes(any_scene_format=False),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
    )
    yield spec.music(
        strip_music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(unit.menu.paint(15, choices.paint()), via.upload_then_start(fixed=800), confirm=read.mode)
    yield spec.layer_limits(
        layers=5,
        colours=6,
        brightness_patterns=3,
        blank=BLANK_LAYER,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Backward", "Forward and Back", "Back and Forward"),
    )
    yield spec.layer_fit(most_random=25, lights_per_segment=2, spare_lights=2)
    yield spec.design(unit.menu.layers(twinkles), via.upload_then_start_as_scene(default=402), confirm=read.mode)
    yield spec.reports(read.mode, read.sections(3, colour_only=False, combined=False, colour=None))


def _compact(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.music(
        _COMPACT_MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.reports(read.mode)


def _counted(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.music(
        _COUNTED_MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="stippling",
    )
    yield spec.reports(read.mode)


def _standard(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.music(
        _music_by_speed,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.reports(read.mode)


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.design(unit.menu.accumulation(_ACCUMULATION), via.upload_then_start("a3", fixed=254), confirm=read.mode)
    yield spec.reports(read.mode)


_LIVE = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=Pacing(reply=0.05, read=0.1, state_poll=0, segment_poll=0, identity_interval=0.0),
    bulk_partial=False,
)
COMPACT = replace(HRGBIC, sku="HZCOMPACT", describe=_compact, connection=_LIVE)
COUNTED = replace(HRGBIC, describe=_counted, connection=_LIVE)
STUDIO = replace(HRGBIC, describe=_studio)
STANDARD = replace(HRGBIC, describe=_standard, connection=_LIVE)
PRESET = replace(
    HRGBIC,
    describe=_accumulation,
    connection=Connection(
        section_pages_report_static_appearance_in_any_mode=False,
        pacing=Pacing(identity_interval=0.0),
        bulk_partial=False,
    ),
)
