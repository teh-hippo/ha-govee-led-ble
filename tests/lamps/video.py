"""A camera strip with two command languages and version-dependent video settings."""

from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path

from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Setting,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing
from custom_components.ha_govee_led_ble.models.video import WhiteBalanceScale, WhiteBalanceSteps
from custom_components.ha_govee_led_ble.models.vocab import (
    Mode0cMusicCode,
    MusicMode,
    Register,
    SelectSpec,
)
from custom_components.ha_govee_led_ble.protocol.writers import camera_controls, standard_commands
from tests.identified import synthetic
from tests.lamps import choices
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import BLANK_LAYER
from tests.lamps.music import STANDARD_MUSIC_MODES
from tests.lamps.picture import BLANK_SCREEN_TIMERS

_GRADIENT = Setting(
    "gradient",
    writer=standard_commands.gradual,
    spec=SelectSpec(Register.GRADUAL, (("off", 0), ("on", 1)), enabled_default=False),
)
_STRIP_DIRECTION = Setting(
    "strip_direction",
    writer=partial(camera_controls.control, "strip_direction"),
    spec=SelectSpec(Register.STRIP_DIRECTION, (("clockwise", 0), ("anticlockwise", 1)), enabled_default=False),
)


def _scene_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        schema = (path.parent / f"{path.parent.name}.ksy").read_text(encoding="utf-8")
        if "dreamview" in schema and "video" in schema:
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing video test catalogue")


_SCENES = _scene_menu()
_CAMERA = choices.camera()
assert isinstance(_CAMERA.white_balance, WhiteBalanceSteps)
_WHITE_BALANCE = replace(_CAMERA.white_balance, adjustable=True)
_PROTOCOLS = ("1/1", "2/1", "3/1", "4/1")
_READS = connect_reads(optional=("wifi_firmware", "wifi_hardware"))

_PROTOCOL_1_1_MUSIC = (
    MusicMode(
        "energetic",
        Mode0cMusicCode.energetic,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Energetic",
    ),
    MusicMode(
        "rhythm",
        Mode0cMusicCode.rhythm,
        supports_calm=True,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
    ),
    MusicMode(
        "spectrum",
        Mode0cMusicCode.spectrum,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Spectrum",
    ),
    MusicMode(
        "rolling",
        Mode0cMusicCode.rolling,
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        supports_calm=False,
        label="Rolling",
    ),
)


def describe(
    unit: Unit, spec: Specification, via: Operations, read: Reports, *, diagrams: bool = False
) -> Iterator[Declaration]:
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
    white = via.kelvin(2000, 9000)

    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(20, 254) if protocol_1_1 else via.percent,
        rgb=SECTIONED,
        white=white,
    )
    yield spec.sections(
        15,
        white=white,
        rgb=SECTIONED,
        brightness=None if protocol_1_1 else via.set_section_levels,
    )
    yield spec.settings(
        via.camera_position("top", "bottom"),
        _GRADIENT,
        via.installation_diagram(1, 2, 3, 4) if diagrams else _STRIP_DIRECTION,
    )
    if expanded:
        yield spec.scenes(_SCENES, via.select_or_upload)
    else:
        yield spec.scenes(_SCENES.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22), via.select_scene)
    yield spec.music(
        _PROTOCOL_1_1_MUSIC if protocol_1_1 else STANDARD_MUSIC_MODES,
        via.music_0c if protocol_1_1 else via.music,
        sensitivity=(0, 99 if protocol_1_1 else 100),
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
        ("movie", "game"),
        _CAMERA.contract,
        sound=expanded,
        edges=via.edge_levels(start=100) if edges else None,
        white_balance=_WHITE_BALANCE if balance else None,
        blank_screen=via.blank_screen(10, 120, BLANK_SCREEN_TIMERS) if edges else None,
    )
    one_brightness = fw.at_least("1.09.00") and hw.at_least("3.02.01")
    yield spec.sync(via.separate_group, max_members=5, same_brightness=one_brightness)
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True, video_only=True),
        via.counted_upload_then_start.with_before_write_interval(0.12) if protocol_1_1 else via.upload_then_start,
    )
    if expanded:
        yield spec.layer_limits(layers=5, colours=6, brightness_patterns=3)
        yield spec.design(unit.menu.layers(blank=BLANK_LAYER), via.upload_then_start_as_scene(default=402))
    yield spec.reports(read.mode, read.camera_status, read.sections(4, colour_only=protocol_1_1), read.video)


def _picture(unit: Unit, spec: Specification, via: Operations, read: Reports, *, border: bool) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=via.kelvin(2000, 9000))
    yield spec.sections(15, rgb=SECTIONED, brightness=via.set_section_levels)
    yield spec.video(
        ("movie", "game"),
        _CAMERA.contract,
        border=border,
        blank_screen=via.blank_screen(10, 120, BLANK_SCREEN_TIMERS) if border else None,
        white_balance=None if border else WhiteBalanceScale(scale=range(1, 101)),
    )
    yield spec.reports(read.mode, read.sections(4), read.video)


HVIDEO = synthetic("HVIDEO", describe, protocols=_PROTOCOLS, reads=_READS)
_FAST = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=Pacing(reply=0.02, read=0.02, identity_interval=0.0),
)
BORDER_VIDEO = synthetic("HVIDEO", partial(_picture, border=True), _FAST, protocols=_PROTOCOLS, reads=_READS)
DIRECT_VIDEO = synthetic("HVIDEO", partial(_picture, border=False), _FAST, protocols=_PROTOCOLS, reads=_READS)
