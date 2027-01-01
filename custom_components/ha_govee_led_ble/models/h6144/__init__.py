"""H6144 RGBIC Strip Lights: two 5 m strips with 50 lights and 15 colour sections."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION, composed_scene
from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..catalogue import SceneOperation, SceneType
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import (
    ANY_FORMAT,
    EVERY_SCENE_OPERATION,
    FORMAT_ZERO_LAYERED_OPERATIONS,
    SceneColours,
)
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    EVERY_EFFECT,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    Span,
    StaticColour,
    SwitchSpec,
    calm_by_default,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .boards import bk_01
from .music import MASKED_MUSIC, STANDARD_MUSIC, short_energetic_selector, uploaded_effects
from .paint import PAINT
from .palette import PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow"))

hardware = as_reported
protocols = ("1/1", "1/2", "2/1")
name_chosen = False
identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    power_refresh=REREAD_EVERYTHING,
    sections_to_read=EVERY_SECTION,
)


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30), start=0, by_type={SceneType.PALETTE: PALETTE_SCENE, SceneType.LAYERED: LAYERED_SCENE}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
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
        else StaticColour(
            send_section_rgb, colour_from_section_pages_not_mode_0b, white_or_its_reported_rgb, swatches=None
        )
    )
    lights = 50

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=11, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=lights,
        brightness_orders=(
            "Brightest-Darkest",
            "Brightest-Darkest-Brightest",
            "Darkest-Brightest",
            "Darkest-Brightest-Darkest",
        ),
        movement_directions=("Forward", "Forward and Backward", "Backward", "Backward and Forward"),
        brightness_types=("Unified", "Gradient"),
        distributions=(
            ("Unified Color", ()),
            ("Based on Number of IC", ("Forward", "Backward")),
            ("Based on Segment", ("Forward", "Backward")),
            ("Based on Segment, Color gradient", ("Forward", "Backward")),
        ),
    )
    yield spec.put_back(
        via.ordinary_look(levels=None, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if unit.hardware_1x
        else via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )
    yield spec.sections(
        15,
        rgb=colour,
        brightness=via.set_section_levels if levels else None,
        lowest_brightness=1 if levels else None,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS if levels else None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.gradual(
            GRADUAL_CONTROL,
            is_on=read.exactly_one,
            recover=True,
            required=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )
    # Only a lamp that edits layers starts an edited scene.
    edited_start = via.scene_selector if levels or fw.at_least("1.04.00") or pair == "1/2" else None
    if fw.at_least("1.04.00") or pair != "1/1":
        # Below 1.04.00 protocol 2/1 takes each scene's code alone.
        route = (
            via.scenes_by_code(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=ANY_FORMAT,
                selects_every_scene=True,
                before_write_interval=scene_wait,
            )
            if fw.below("1.04.00") and pair == "2/1"
            else via.scenes_by_upload(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=frozenset({0, 1}),
                palette_colours=(4, 4),
                compose=composed_scene,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ).with_recolouring(SCENE_COLOURS)
            if levels
            else via.scenes_by_upload(
                operations=FORMAT_ZERO_LAYERED_OPERATIONS,
                scene_formats=frozenset({0}),
                palette_colours=(4, 4),
                compose=None,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ).with_recolouring(SCENE_COLOURS)
        )
        yield spec.scenes(
            unit.menu.scenes,
            route,
            confirm=read.mode,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22, names=_SHORT_LIST_NAMES),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=read.mode,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    uploaded_music = (protocol_1 and unit.hardware_1x and fw.at_least("1.07.00")) or (
        pair == "2/1" and bk_01(hw) and fw.at_least("2.04.00")
    )
    editor = MASKED_MUSIC if protocol_1 else STANDARD_MUSIC
    inline = editor if uploaded_music else calm_by_default(editor)
    yield spec.reports(read.music(described_music))
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        # The newer menu sends Energetic with no colour flag; the older one sends the colour kept.
        via.music if not protocol_1 else short_energetic_selector if uploaded_music else via.masked_music,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x and protocol_1 and fw.at_least("1.07.00") else 0.0,
        confirm=read.mode,
        start_mode="energetic",
        upload_reply="status",
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        )
        if uploaded_music
        else CarryOver(
            sensitivity=KEPT,
            style=EVERY_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    yield spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        )
        if protocol_1
        else via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    # The sketch tab starts Paint as number 800 on every firmware; with section brightness the DIY page offers any slot.
    paint = (
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
        )
        if levels
        else via.upload_then_start(
            fixed=800,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
        )
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        paint,
        confirm=read.mode,
    )
    if levels or fw.at_least("1.04.00") or pair == "1/2":
        layers = via.upload_then_start_as_scene(
            default=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
            authored_before_write_interval=wait_on_1x,
        )
        yield spec.design(unit.menu.layers(templates), layers, confirm=read.mode)
    yield spec.reports(
        read.mode,
        read.sections(
            3 if levels else 4,
            colour=read.sections_show_white_rgb,
            colour_only=not levels,
        ),
    )
    if levels:
        yield spec.reports(read.section_level_zero_shows(100))
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
