"""H6144 RGBIC Strip Lights: two 5 m strips with 50 lights and 15 colour sections."""

from collections.abc import Iterator

from ...models.status import Read
from ..identity import Advertised, Decision, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..status import Connection, Pacing
from ..vocab import (
    RGB_WHITE,
    Span,
    StaticColour,
    calm_by_default,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .boards import bk_01
from .music import MASKED_MUSIC, STANDARD_MUSIC, short_energetic_selector, uploaded_effects
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow"))

protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_1 = pair in ("1/1", "1/2")
    levels = (
        fw.at_least("0.00.01") and ((hw.at_least("0.00.01") and hw.below("1.00.00")) or hw.at_least("2.00.00"))
    ) or (fw.at_least("1.06.00") and hw.at_least("1.00.01") and hw.below("2.00.00"))
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = (
        white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin,
            white.kelvin,
            read=colour_from_section_pages_not_mode_0b,
            agrees=white_or_its_reported_rgb,
        )
        if levels
        else StaticColour(send_section_rgb, colour_from_section_pages_not_mode_0b, white_or_its_reported_rgb)
    )
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15)
    yield spec.layer_limits(
        layers=5,
        colours=6,
        fewest_colours=1,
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
    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if unit.hardware_1x
        else via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        15,
        rgb=colour,
        brightness=via.set_section_levels if levels else None,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS if levels else None,
    )
    yield spec.settings(via.gradual(recover=True))
    if fw.at_least("1.04.00") or pair != "1/1":
        unfiltered = fw.below("1.04.00") and pair == "2/1"
        upload = via.select_or_upload if levels else via.layered_scenes(any_scene_format=unfiltered)
        yield spec.scenes(
            unit.menu.scenes,
            upload.with_before_write_interval(scene_wait),
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22, names=_SHORT_LIST_NAMES),
            via.select_scene,
            confirm=read.mode,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    uploaded_music = (protocol_1 and unit.hardware_1x and fw.at_least("1.07.00")) or (
        pair == "2/1" and bk_01(hw) and fw.at_least("2.04.00")
    )
    editor = MASKED_MUSIC if protocol_1 else STANDARD_MUSIC
    inline = editor if uploaded_music else calm_by_default(editor)
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        short_energetic_selector if protocol_1 else via.music,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x and protocol_1 and fw.at_least("1.07.00") else 0.0,
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12)
        if protocol_1
        else via.upload_then_start(slots=DIY_SLOTS),
        confirm=read.mode,
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    # The sketch tab starts Paint as number 800 on every firmware; with section brightness the DIY page offers any slot.
    paint = via.upload_then_start(slots=DIY_SLOTS) if levels else via.upload_then_start(fixed=800)
    yield spec.design(unit.menu.paint(lights, PAINT), paint.with_before_write_interval(wait_on_1x), confirm=read.mode)
    if levels or fw.at_least("1.04.00") or pair == "1/2":
        layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
        if levels:
            layers = layers.with_authored_brightness_algorithm(1)
        yield spec.design(unit.menu.layers(templates), layers, confirm=read.mode)
    yield spec.reports(
        read.mode,
        read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels, combined=False),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
