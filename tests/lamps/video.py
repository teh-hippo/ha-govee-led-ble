"""A camera strip with two command languages and version-dependent video settings."""

from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path

from custom_components.ha_govee_led_ble.models.authoring import Slider
from custom_components.ha_govee_led_ble.models.catalogue import SceneOperation
from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.layered_presets import LayerCounts
from custom_components.ha_govee_led_ble.models.music import (
    BY_LAMP,
    KEPT,
    NO_EFFECT,
    RED,
    CarryOver,
    Span,
)
from custom_components.ha_govee_led_ble.models.music_replies import described_music
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Setting,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.scenes import EVERY_SCENE_OPERATION
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.models.video import WhiteBalanceScale, WhiteBalanceSteps
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    Mode0cMusicCode,
    MusicMode,
    Register,
    SelectSpec,
    SensorSpec,
    VideoSetting,
)
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from custom_components.ha_govee_led_ble.protocol.writers import camera_controls, standard_commands, standard_queries
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import FIXED_DIY_DESTINATION, composed_scene
from tests.identified import synthetic, with_scenes_of
from tests.lamps import choices
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PACING, PLAIN
from tests.lamps.layered import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from tests.lamps.music import STANDARD_MUSIC_MODES
from tests.lamps.picture import BLANK_SCREEN_TIMERS, NAMES, SAME_TONE_DETECTION
from tests.lamps.speeds import SPEED_NAMES

DIY_SLOTS = (1, 240)
_MODE_SETTINGS = frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION})
_CAMERA_POSITION = SelectSpec(
    Register.CAMERA_POSITION,
    (("top", 0), ("bottom", 1)),
    title="camera_position",
    enabled_default=False,
    visible_default=True,
    reported_in=Register.CAMERA_POSITION,
)
_DIAGRAMS = SelectSpec(
    Register.STRIP_DIRECTION,
    (("diagram_1", 3), ("diagram_2", 4), ("diagram_3", 2), ("diagram_4", 5)),
    title="strip_direction",
    enabled_default=False,
    visible_default=True,
    reported_in=Register.STRIP_DIRECTION,
)
_CAMERA_SENSOR = SensorSpec(
    Read.CAMERA_STATUS, ("absent", "healthy", "incompatible", "unknown"), unread="unknown", enabled_default=True
)

_GRADIENT = Setting(
    "gradient",
    writer=standard_commands.gradual,
    query=standard_queries.gradual,
    spec=SelectSpec(
        Register.GRADUAL,
        (("off", 0), ("on", 1)),
        title="gradient",
        enabled_default=False,
        visible_default=True,
        reported_in=Register.GRADUAL,
    ),
    required=True,
    is_on=exactly_one,
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
)
_STRIP_DIRECTION = Setting(
    "strip_direction",
    writer=partial(camera_controls.control, "strip_direction"),
    spec=SelectSpec(
        Register.STRIP_DIRECTION,
        (("clockwise", 0), ("anticlockwise", 1)),
        title="strip_direction",
        enabled_default=False,
        visible_default=True,
        reported_in=Register.STRIP_DIRECTION,
    ),
    required=False,
    recover=True,
    readable=True,
    trusts_ack=False,
    ack_each=False,
)


def _scene_folder() -> str:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        schema = (path.parent / f"{path.parent.name}.ksy").read_text(encoding="utf-8")
        if "dreamview" in schema and "video" in schema:
            return path.parent.name
    raise RuntimeError("Missing video test catalogue")


_CAMERA = choices.camera()
assert isinstance(_CAMERA.white_balance, WhiteBalanceSteps)
_WHITE_BALANCE = replace(_CAMERA.white_balance, adjustable=True)
_PROTOCOLS = ("1/1", "2/1", "3/1", "4/1")
_READS = connect_reads(optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware"))

_PROTOCOL_1_1_MUSIC = (
    MusicMode(
        "energetic",
        Mode0cMusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Energetic",
        starts=BY_LAMP,
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        Mode0cMusicCode.rhythm,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
        starts=BY_LAMP,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
    ),
    MusicMode(
        "spectrum",
        Mode0cMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label="Spectrum",
        starts=BY_LAMP,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
    ),
    MusicMode(
        "rolling",
        Mode0cMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label="Rolling",
        starts=BY_LAMP,
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
    ),
)


def describe(
    unit: Unit, spec: Specification, via: Operations, read: Reports, *, diagrams: bool = False
) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    protocol_1_1 = unit.protocol == "1/1"
    fw, hw = unit.firmware, unit.hardware
    expanded = (
        unit.protocol in ("3/1", "4/1")
        or (fw.at_least("1.06.01") and hw.at_least("1.00.00") and hw.below("2.00.00"))
        or (
            fw.at_least("1.07.02")
            and hw.at_least("3.00.00")
            and hw.below("4.00.00")
            and (hw.below("3.04.00") or hw.at_least("3.05.00"))
        )
    )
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
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if protocol_1_1
        else via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.brush(RED)
    yield spec.sections(
        15,
        white=white,
        rgb=SECTIONED,
        brightness=None if protocol_1_1 else via.set_section_levels,
        lowest_brightness=None if protocol_1_1 else 1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.settings(
        via.camera_position(
            _CAMERA_POSITION,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        ),
        _GRADIENT,
        via.installation_diagram(
            _DIAGRAMS,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
        if diagrams
        else _STRIP_DIRECTION,
    )
    if expanded:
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
            ),
            confirm=read.mode,
            speed_names=SPEED_NAMES,
            start=via.scene_selector,
            edited_start=None,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=read.mode,
            speed_names=SPEED_NAMES,
            start=via.scene_selector,
            edited_start=None,
        )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        _PROTOCOL_1_1_MUSIC if protocol_1_1 else STANDARD_MUSIC_MODES,
        via.music_0c if protocol_1_1 else via.music,
        sensitivity=Span(0, 99, 99) if protocol_1_1 else Span(0, 100, 100),
        confirm=read.mode,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode=(_PROTOCOL_1_1_MUSIC if protocol_1_1 else STANDARD_MUSIC_MODES)[0].slug,
        upload_reply=None,
        before_write_interval=0.0,
    )
    wifi, board = unit.wifi_firmware, unit.wifi_hardware
    edges = (
        fw.at_least("1.10.02")
        and hw.one_of("3.02.01", "3.02.10")
        and wifi.at_least("1.00.30")
        and board.one_of("1.03.00")
    )
    balance = (
        fw.at_least("1.08.11") and hw.at_least("3.02.01") and wifi.at_least("1.00.23") and board.at_least("1.03.00")
    )
    yield spec.video(
        (("movie", "Movie"), ("game", "Game")),
        _CAMERA.contract,
        sound=expanded,
        names=NAMES,
        edges=via.edge_levels(preserve_pair=False, editor=Slider(1, 100, 50), confirm=ACK) if edges else None,
        white_balance=_WHITE_BALANCE if balance else None,
        blank_screen=via.blank_screen(
            SAME_TONE_DETECTION, 10, 120, BLANK_SCREEN_TIMERS, is_on=exactly_one, evidence=ACK, start=False
        )
        if edges
        else None,
        border=None,
        confirm=read.mode,
        mode_settings=_MODE_SETTINGS,
    )
    one_brightness = fw.at_least("1.09.00") and hw.at_least("3.02.01")
    yield spec.sync(
        via.separate_group,
        max_members=5,
        member_brightness_bounds=(1, 100),
        saturation_bounds=(1, 100),
        softness_bounds=(1, 100),
        is_on=exactly_one,
        announced_is_on=exactly_one,
        same_brightness_is_on=exactly_one if one_brightness else None,
        confirm=ACK,
    )
    yield spec.design(
        unit.menu.narrowed_palettes(choices.PALETTE, combined=True, listed_families=frozenset({"video"})),
        via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        )
        if protocol_1_1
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
    if expanded:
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
            unit.menu.layers,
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
    yield spec.reports(
        read.mode,
        read.camera_status(_CAMERA_SENSOR, only_in="video"),
        read.sections(4, colour_only=protocol_1_1, colour=None),
        read.video,
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


def _picture(unit: Unit, spec: Specification, via: Operations, read: Reports, *, border: bool) -> Iterator[Declaration]:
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
        white=via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False),
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.brush(RED)
    yield spec.sections(
        15,
        rgb=SECTIONED,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=(0, 0, 0),
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    yield spec.video(
        (("movie", "Movie"), ("game", "Game")),
        _CAMERA.contract,
        border=via.black_border(is_on=exactly_one, evidence=Read.BLACK_BORDER, start=False) if border else None,
        blank_screen=via.blank_screen(
            SAME_TONE_DETECTION, 10, 120, BLANK_SCREEN_TIMERS, is_on=exactly_one, evidence=ACK, start=False
        )
        if border
        else None,
        white_balance=None
        if border
        else WhiteBalanceScale(scale=range(1, 101), adjustable=True, start=None, evidence=Read.WHITE_BALANCE),
        sound=False,
        names=NAMES,
        confirm=read.mode,
        mode_settings=_MODE_SETTINGS,
    )
    yield spec.reports(read.mode, read.sections(4, colour_only=False, colour=None), read.video)
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.SEGMENTS),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=(Read.SEGMENTS,)),
    )


HVIDEO = with_scenes_of(synthetic("HVIDEO", describe, PLAIN, protocols=_PROTOCOLS, reads=_READS), _scene_folder())
_FAST = replace(PLAIN, pacing=replace(PACING, reply=0.02, read=0.02))
BORDER_VIDEO = with_scenes_of(
    synthetic("HVIDEO", partial(_picture, border=True), _FAST, protocols=_PROTOCOLS, reads=_READS), _scene_folder()
)
DIRECT_VIDEO = with_scenes_of(
    synthetic("HVIDEO", partial(_picture, border=False), _FAST, protocols=_PROTOCOLS, reads=_READS), _scene_folder()
)
