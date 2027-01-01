"""Studio editors with their matching upload and selector routes."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from custom_components.ha_govee_led_ble.models.layered_presets import LayerCounts
from custom_components.ha_govee_led_ble.models.music import KEPT, NO_EFFECT, CarryOver
from custom_components.ha_govee_led_ble.models.music_replies import described_music
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.scenes import (
    ANY_FORMAT,
    EVERY_SCENE_OPERATION,
    FORMAT_ZERO_LAYERED_OPERATIONS,
)
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import (
    RED,
    MusicMode,
    Span,
)
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import composed_scene
from tests.identified import with_scenes_of
from tests.lamps import HRGBIC, choices
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PACING, PLAIN
from tests.lamps.layered import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE, twinkles
from tests.lamps.music import BLOOM, ENERGETIC_WITH_PALETTE, SHINY, STANDARD_MUSIC_MODES, strip_music
from tests.lamps.recipes import LONG_STRIP, day_and_night_mode, fountain_mode, hopping_mode, piano_mode, separation_mode
from tests.lamps.speeds import SPEED_NAMES

DIY_SLOTS = (1, 240)


def _forest_folder() -> str:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 11836 for scene in scenes):
            return path.parent.name
    raise RuntimeError("Missing Forest test catalogue")


_COMPACT_MUSIC = choices.music("meteor", start=None).programmes
_COUNTED_MUSIC = choices.music("combined", start=None).programmes
_ACCUMULATION = choices.editor("accumulation")


def _piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP else 10
    return piano_mode(lights, keys=keys, speed=speed)


def _day_and_night(lights: int) -> MusicMode:
    """The piece count is fixed by the strip and sets the starting speed, which alone can be changed."""
    pieces = max(1, (lights * 7 + 49) // 50 if lights >= LONG_STRIP else lights // 2)
    most = (lights + 4) // 5 if lights >= LONG_STRIP else lights // 2
    fastest = min(max(1, most), 50)
    speed = Span(1, fastest, min(pieces, fastest))
    return day_and_night_mode(pieces, count=None, speed=speed)


def _alone(*modes: MusicMode) -> tuple[MusicMode, ...]:
    return tuple(replace(mode, sensitivity_alone=True) for mode in modes)


def _music_by_speed(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        *_alone(ENERGETIC_WITH_PALETTE),
        *inline,
        *_alone(
            separation_mode(lights),
            hopping_mode(lights),
            _piano_keys(lights),
            fountain_mode(lights),
            _day_and_night(lights),
            BLOOM,
            SHINY,
        ),
    )


def _studio(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.layout(lights=15)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.brush(RED)
    yield spec.sections(
        15,
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            compose=composed_scene,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        )
        if unit.firmware.at_least("1.06.00")
        else via.scenes_by_upload(
            operations=FORMAT_ZERO_LAYERED_OPERATIONS,
            scene_formats=ANY_FORMAT,
            compose=None,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=read.mode,
        speed_names=SPEED_NAMES,
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        strip_music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
    )
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.paint(15, choices.paint()),
        via.upload_then_start(
            fixed=800,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=15,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Forward and Back", "Backward", "Back and Forward"),
        brightness_types=("Unified", "Gradient"),
        distributions=(
            ("Unified", ()),
            ("By IC", ("Forward", "Backward")),
            ("By Segment", ("Forward", "Backward")),
            ("By Segment with Gradient", ("Forward", "Backward")),
        ),
    )
    yield spec.design(
        unit.menu.layers(twinkles),
        via.upload_then_start_as_scene(
            default=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
            authored_before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    yield spec.reports(read.mode, read.sections(3, colour_only=False, colour=None))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def _compact(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        _COMPACT_MUSIC,
        None,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
    )
    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def _counted(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        _COUNTED_MUSIC,
        None,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="stippling",
        upload_reply="status",
        before_write_interval=0.0,
    )
    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def _standard(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.layout(lights=15)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        _music_by_speed,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
    )
    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.put_back(
        via.ordinary_look(levels=via.levels_one_by_one, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        confirm_power=read.power,
        power_is_on=exactly_one,
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        confirm_rgb=read.ack,
        confirm_white=None,
    )
    yield spec.design(
        unit.menu.accumulation(_ACCUMULATION),
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.reports(read.mode)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


_LIVE = replace(PLAIN, pacing=replace(PACING, reply=0.05, read=0.1, state_poll=0, segment_poll=0))
COMPACT = replace(HRGBIC, sku="HZCOMPACT", describe=_compact, connection=_LIVE)
COUNTED = replace(HRGBIC, describe=_counted, connection=_LIVE)
STUDIO = with_scenes_of(replace(HRGBIC, describe=_studio), _forest_folder())
STANDARD = replace(HRGBIC, describe=_standard, connection=_LIVE)
PRESET = replace(
    HRGBIC,
    describe=_accumulation,
    connection=PLAIN,
)
