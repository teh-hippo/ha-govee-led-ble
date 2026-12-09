"""Test-only lamps: shapes no shipped model has yet, for tests of what models share.

Each lamp's schema is tests/lamps/<sku>.ksy, compiled by `make protocol` against the shipped blocks and loaded here as
if it were a shipped schema.
"""

import json
import sys
from collections.abc import Callable
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    BLUE,
    CEILING_NATIVE_PRESETS,
    DIY_ROUTE,
    EARLY_COMMANDS,
    GREEN,
    LAYERED_ROUTE,
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    ORANGE,
    PHYSICAL_IC_PAINT,
    RED,
    SEGMENT_READS,
    STANDARD_CONFIRM,
    STANDARD_EFFECTS,
    STANDARD_PAINT,
    STANDARD_PALETTE,
    STATE_READS,
    VERSION_READS,
    WHOLE_COLOUR,
    WIFI_VERSION_READS,
    YELLOW,
    BlankScreenPolicy,
    BrightnessRegister,
    Cap,
    Case,
    Clock,
    ConnectRead,
    EffectKind,
    EffectRoute,
    KelvinTable,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    NativeFamily,
    Part,
    PolledRead,
    Read,
    Rule,
    SceneGeometry,
    Scenes,
    SceneType,
    StandardCommands,
    StandardStatus,
    Start,
    Switch,
    Transfer,
    Video,
    VideoMode,
    VideoSettings,
    When,
    Writers,
    music_parameter_specs,
    rgbic_layered_presets,
)
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies

_GENERATED = Path(__file__).parent / "generated"
_PACKAGE = "custom_components.ha_govee_led_ble.protocol.generated"
_MODELS = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"

for _path in sorted(_GENERATED.glob("*.py")):
    _spec = spec_from_file_location(f"{_PACKAGE}.{_path.stem}", _path)
    assert _spec is not None and _spec.loader is not None, "run make protocol"
    _module = module_from_spec(_spec)
    sys.modules[_spec.name] = _module
    _spec.loader.exec_module(_module)


def _catalogue_folder(match: Callable[[dict[str, Any], Path], bool]) -> str:
    for path in sorted(_MODELS.glob("*/scenes.json")):
        catalogue = json.loads(path.read_text(encoding="utf-8"))
        if match(catalogue, path.parent):
            return path.parent.name
    raise RuntimeError("a test catalogue source is missing")


_RGBIC_FOLDER = _catalogue_folder(
    lambda data, _path: any(
        scene.get("scene_id") == 1013 and scene.get("effect_id") == 11836 for scene in data["effects"]
    )
)
_PAGES_FOLDER = _catalogue_folder(
    lambda data, _path: any(
        scene.get("scene_id") == 1013 and scene.get("effect_id") == 12747 for scene in data["effects"]
    )
)
_VIDEO_FOLDER = _catalogue_folder(lambda _data, path: "dreamview" in (path / f"{path.name}.ksy").read_text())
_EARLY_FOLDER = _catalogue_folder(
    lambda data, path: (
        len(data["effects"]) == 240
        and "Dracarys" in (scene["name"] for scene in data["effects"])
        and "dreamview" not in (path / f"{path.name}.ksy").read_text()
    )
)
_NATIVE_FOLDER = _catalogue_folder(lambda data, _path: any(scene.get("scene_type") == 5 for scene in data["effects"]))

_SEGMENTS = 15
_RING = tuple(range(1, _SEGMENTS))
_KELVIN = KelvinTable(2000, 9000)
_CAPS = frozenset(
    {
        *(Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SCENE, Cap.MUSIC),
        *(Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP),
    }
)
_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)
_STATUS = StandardStatus(segment_group_size=3, retained_palette=True)
_MUSIC = Music(
    modes=(
        MusicMode(
            "energetic",
            0x05,
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode("rhythm", 0x03, default_sensitivity=99, supports_calm=True),
        MusicMode("spectrum", 0x04, default_sensitivity=99),
        MusicMode("rolling", 0x06, default_sensitivity=99),
        MusicMode(
            "separation",
            0x32,
            MusicPreset((ORANGE, RED, YELLOW, BLUE, GREEN), {"point": 1, "gradient": 1, "speed": 94}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "hopping",
            0x33,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "background": RED,
                    "rel_brightness": 50,
                    "speed": 98,
                    "piece_length_min": 1,
                    "piece_length_max": 3,
                    "piece_count_min": 2,
                    "piece_count_max": 6,
                },
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE,
                {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7},
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 0, "piece_len": 1, "piece_num": 5, "speed": 80}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "day_and_night",
            0x37,
            MusicPreset(MUSIC_PALETTE, {"piece_count": 1, "speed": 10, "gradient": 0}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "bloom",
            0x30,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=True,
        ),
        MusicMode(
            "shiny",
            0x31,
            MusicPreset(
                (RED, ORANGE, YELLOW, GREEN, BLUE),
                {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10},
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=True,
        ),
    )
)
_MUSIC = replace(
    _MUSIC,
    modes=tuple(
        replace(mode, parameters=music_parameter_specs(mode.slug, _SEGMENTS, mode.preset.settings))
        if mode.preset is not None
        else mode
        for mode in _MUSIC.modes
    ),
)
_EFFECTS = {
    **STANDARD_EFFECTS,
    EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
    EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
    EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
}

HRGBIC = Model(
    sku="HRGBIC",
    protocol_ids=frozenset({(10, 1)}),
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_RGBIC_FOLDER, frozenset({0, 1}), SceneGeometry(physical_ic_count=15)),
    effects=_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(15),
    lights=15,
    confirmation_issue=443,
    rules=(
        Rule(
            "scene format 1 follows the test identity versions",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

HEARLY = Model(
    sku="HEARLY",
    protocol_ids=frozenset({(10, 1)}),
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_EARLY_FOLDER, frozenset({0, 1}), SceneGeometry(physical_ic_count=30)),
    effects=_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    lights=30,
    switches=frozenset({Switch.GRADUAL}),
    rules=(
        Rule(
            "scene format 1 follows the test identity versions",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

_PAGE_STATUS = replace(_STATUS, colour_mode_selector=1)
HPAGES = Model(
    sku="HPAGES",
    protocol_ids=frozenset({(2, 1), (3, 1)}),
    caps=_CAPS,
    commands=_COMMANDS,
    status=_PAGE_STATUS,
    music=_MUSIC,
    scenes=Scenes(_PAGES_FOLDER, frozenset({0, 1}), SceneGeometry(physical_ic_count=15)),
    effects=_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(15),
    lights=15,
    rules=(
        Rule(
            "a 3/1 identity on newer hardware answers four sections per page",
            cases=(
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({(3, 1)})),),
                    {"status": replace(_PAGE_STATUS, segment_group_size=4)},
                ),
            ),
            otherwise={"status": _PAGE_STATUS},
        ),
        Rule(
            "scene format 1 follows the test identity versions",
            cases=(Case((When("1.06.00", "1.00.02"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

_VIDEO_PROTOCOLS = frozenset({(1, 1), (2, 1), (3, 1), (4, 1)})
_VIDEO_EARLY = frozenset({(1, 1)})
_VIDEO_STANDARD = frozenset({(2, 1), (3, 1), (4, 1)})
_VIDEO_NEWER = frozenset({(3, 1), (4, 1)})
_VIDEO_CAPS = _CAPS | {Cap.VIDEO}
_VIDEO_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, *WIFI_VERSION_READS, *STATE_READS, *SEGMENT_READS),
)
_VIDEO_MUSIC = Music(
    modes=(
        MusicMode("energetic", 0x05, default_sensitivity=100, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", 0x03, default_sensitivity=100, supports_calm=True),
        MusicMode("spectrum", 0x04, default_sensitivity=100),
        MusicMode("rolling", 0x06, default_sensitivity=100),
    ),
    sensitivity_max=100,
    sensitivity_default=100,
)
_VIDEO_EARLY_MUSIC = Music(
    modes=(
        MusicMode("energetic", 0x00, default_sensitivity=99, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", 0x05, default_sensitivity=99, supports_calm=True),
        MusicMode("spectrum", 0x03, default_sensitivity=99),
        MusicMode("rolling", 0x02, default_sensitivity=99),
    ),
)
_VIDEO_REGISTER = BrightnessRegister(20, 254)
_VIDEO_COMMANDS_EARLY = StandardCommands(
    segments=_SEGMENTS,
    kelvin=_KELVIN,
    brightness=_VIDEO_REGISTER.to_wire,
    brightness_reply=_VIDEO_REGISTER.from_wire,
    writers=Writers(
        brightness=EARLY_COMMANDS.brightness,
        static_colour=EARLY_COMMANDS.static_colour,
        music_selector=EARLY_COMMANDS.music_selector,
    ),
)
_VIDEO_STATUS_EARLY = replace(_VIDEO_STATUS, segment_query="colour_segments", colour_mode_selector=1)
_VIDEO_PALETTE = replace(DIY_ROUTE, destination_range=(1, 240))
_VIDEO_PALETTE_EARLY = EffectRoute(
    Transfer.A1,
    Start.DIY,
    destination_range=(1, 240),
)
_VIDEO_SCENES = Scenes(_VIDEO_FOLDER, frozenset({0, 1}))
HVIDEO = Model(
    sku="HVIDEO",
    protocol_ids=_VIDEO_PROTOCOLS,
    caps=_VIDEO_CAPS,
    commands=_COMMANDS,
    status=_VIDEO_STATUS,
    scenes=_VIDEO_SCENES,
    palette=STANDARD_PALETTE,
    effects={EffectKind.PALETTE: _VIDEO_PALETTE},
    upload_acks=frozenset(),
    video=Video(
        modes=(VideoMode("movie", 0), VideoMode("game", 1)),
        authoring_defaults=VideoSettings(whole_screen=True),
        white_balance=(
            (7, 10),
            (8, 8),
            (9, 5),
            (10, 8),
            (10, 6),
            (11, 6),
            (12, 7),
            (12, 6),
            (13, 5),
            (13, 3),
            (14, 5),
            (14, 3),
            (15, 4),
            (15, 3),
            (16, 5),
            (16, 4),
            (16, 3),
            (18, 6),
            (18, 4),
            (21, 5),
        ),
        edges=("left", "top", "right", "bottom"),
        blank_screen=BlankScreenPolicy(2, 10, 120),
    ),
    dreamview_members=5,
    rules=(
        Rule(
            "the test identity's protocol selects its command language",
            cases=(
                Case(
                    (When(protocol_ids=_VIDEO_STANDARD),),
                    {
                        "caps": _VIDEO_CAPS,
                        "commands": _COMMANDS,
                        "status": _VIDEO_STATUS,
                        "music": _VIDEO_MUSIC,
                        "scenes.type_selectors": {},
                        "effects.palette": _VIDEO_PALETTE,
                        "effects.palette_combined": _VIDEO_PALETTE,
                    },
                ),
                Case(
                    (When(protocol_ids=_VIDEO_EARLY),),
                    {
                        "caps": _VIDEO_CAPS - {Cap.SEGMENT_BRIGHTNESS},
                        "commands": _VIDEO_COMMANDS_EARLY,
                        "status": _VIDEO_STATUS_EARLY,
                        "music": _VIDEO_EARLY_MUSIC,
                        "scenes.type_selectors": {SceneType.PALETTE: 199, SceneType.LAYERED: 401},
                        "effects.palette": _VIDEO_PALETTE_EARLY,
                        "effects.palette_combined": _VIDEO_PALETTE_EARLY,
                    },
                ),
            ),
            otherwise={
                "caps": frozenset({Cap.POWER}),
                "commands": _VIDEO_COMMANDS_EARLY,
                "status": _VIDEO_STATUS_EARLY,
                "music": _VIDEO_EARLY_MUSIC,
                "scenes.type_selectors": {},
                "effects.palette": None,
                "effects.palette_combined": None,
            },
        ),
        Rule(
            "scene uploads and video sound follow the test identity versions",
            cases=(
                Case(
                    (
                        When("1.06.01", "1.00.00", "2.00.00", _VIDEO_EARLY | frozenset({(2, 1)})),
                        When("1.07.02", "3.00.00", "3.04.00", _VIDEO_EARLY | frozenset({(2, 1)})),
                        When("1.07.02", "3.05.00", "4.00.00", _VIDEO_EARLY | frozenset({(2, 1)})),
                        When(protocol_ids=_VIDEO_NEWER),
                    ),
                    {
                        "scenes.scene_formats": frozenset({0, 1}),
                        "scenes.selector_codes": frozenset(),
                        "scenes.uploads": True,
                        "video_sound_effects": True,
                        "effects.layered": LAYERED_ROUTE,
                    },
                ),
            ),
            otherwise={
                "scenes.scene_formats": frozenset({0}),
                "scenes.selector_codes": frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}),
                "scenes.uploads": False,
                "video_sound_effects": False,
                "effects.layered": None,
            },
        ),
        Rule(
            "relative brightness and blank screen follow the complete test identity",
            cases=(
                Case(
                    (
                        When(
                            "1.10.02",
                            hardware_one_of=frozenset({"3.02.01", "3.02.10"}),
                            wifi_firmware_at_least="1.00.30",
                            wifi_hardware_one_of=frozenset({"1.03.00"}),
                        ),
                    ),
                    {"video_registers.relative_brightness": True, "video_registers.blank_screen": True},
                ),
            ),
            otherwise={"video_registers.relative_brightness": False, "video_registers.blank_screen": False},
        ),
        Rule(
            "white balance follows the complete test identity",
            cases=(
                Case(
                    (
                        When(
                            "1.08.11",
                            "3.02.01",
                            wifi_firmware_at_least="1.00.23",
                            wifi_hardware_at_least="1.03.00",
                        ),
                    ),
                    {"video_registers.white_balance": True},
                ),
            ),
            otherwise={"video_registers.white_balance": False},
        ),
        Rule(
            "camera controls need a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), {"camera_controls": True}),),
            otherwise={"camera_controls": False},
        ),
        Rule(
            "DreamView needs a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), {"dreamview": True}),),
            otherwise={"dreamview": False},
        ),
        Rule(
            "the group shares brightness on the qualified test identity",
            cases=(Case((When("1.09.00", "3.02.01"),), {"dreamview_same_brightness": True}),),
            otherwise={"dreamview_same_brightness": False},
        ),
    ),
    default_effect_families=frozenset({"video"}),
)

# A panel (part 0, the last segment, dimmed with the lamp) and a ring (part 1, the rest, dimmed by its segments);
# its gradual register is a switch, with no camera.
PARTS = Model(
    sku="HPART",
    protocol_ids=frozenset(),
    caps=frozenset(
        {Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS}
        | {Cap.SEGMENT_COLOUR_TEMP}
    ),
    commands=StandardCommands(segments=_SEGMENTS, kelvin=KelvinTable(2700, 6500)),
    status=StandardStatus(segment_group_size=3),
    parts=(
        Part("panel", (_SEGMENTS,), 0, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.BRIGHTNESS})),
        Part("ring", _RING, 1, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_BRIGHTNESS})),
    ),
    switches=frozenset({Switch.GRADUAL}),
)

BULK = replace(
    PARTS,
    sku="HBULK",
    status=replace(PARTS.status, bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS})),
    power_on_behaviour=True,
)

_NATIVE_SEGMENTS = 13
_NATIVE_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(
        *VERSION_READS,
        *WIFI_VERSION_READS,
        ConnectRead(Read.POWER),
        ConnectRead(Read.COLOUR_MODE),
    ),
    polled=(
        PolledRead(Read.POWER, Clock.EVERY_POLL),
        PolledRead(Read.COLOUR_MODE, Clock.STATE),
    ),
    bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}),
)
_NATIVE_PARTS = (
    Part("panel", (_NATIVE_SEGMENTS,), 0, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.BRIGHTNESS})),
    Part("ring", tuple(range(1, _NATIVE_SEGMENTS)), 1, frozenset({Cap.RGB, Cap.COLOUR_TEMP})),
)
_NATIVE_COMMANDS = StandardCommands(segments=_NATIVE_SEGMENTS, kelvin=KelvinTable(2700, 6500))
_NATIVE_CAPS = frozenset({Cap.POWER, Cap.BRIGHTNESS, Cap.SCENE})
_NATIVE_WHOLE_CAPS = _NATIVE_CAPS | {Cap.RGB, Cap.COLOUR_TEMP}
_NATIVE_SECTION_CAPS = _NATIVE_WHOLE_CAPS | {Cap.SEGMENT_RGB, Cap.SEGMENT_COLOUR_TEMP}
_NATIVE_BASE: dict[str, Any] = {
    "caps": _NATIVE_CAPS,
    "commands": _NATIVE_COMMANDS,
    "status": _NATIVE_STATUS,
}
_NATIVE_WHOLE: dict[str, Any] = {
    **_NATIVE_BASE,
    "caps": _NATIVE_WHOLE_CAPS,
    "commands": replace(_NATIVE_COMMANDS, segments=1, writers=Writers(static_colour=WHOLE_COLOUR)),
    "parts": (Part("panel", (), 0, frozenset({Cap.BRIGHTNESS})), Part("ring", (), 1)),
}
_NATIVE_SECTIONS: dict[str, Any] = {
    **_NATIVE_WHOLE,
    "caps": _NATIVE_SECTION_CAPS,
    "commands": _NATIVE_COMMANDS,
    "parts": _NATIVE_PARTS,
}
_NATIVE_SECTIONS_RGB: dict[str, Any] = {
    **_NATIVE_SECTIONS,
    "caps": _NATIVE_SECTION_CAPS - {Cap.SEGMENT_COLOUR_TEMP},
    "parts": tuple(replace(part, caps=part.caps - {Cap.COLOUR_TEMP}) for part in _NATIVE_PARTS),
}
_NATIVE_NO_COLOUR: dict[str, Any] = {
    **_NATIVE_WHOLE,
    "caps": _NATIVE_CAPS,
    "commands": _NATIVE_COMMANDS,
    "parts": (Part("panel", (), 0), Part("ring", (), 1)),
}
_NATIVE_OWNER = When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"}))
NATIVE = Model(
    sku="HNATIVE",
    protocol_ids=frozenset({(1, 1), (1, 2), (1, 3)}),
    caps=_NATIVE_BASE["caps"],
    commands=_NATIVE_COMMANDS,
    status=_NATIVE_STATUS,
    confirm={**STANDARD_CONFIRM, Cap.BRIGHTNESS: ACK},
    scenes=Scenes(_NATIVE_FOLDER, frozenset({0})),
    effects={
        EffectKind.NATIVE_DIY: EffectRoute(
            Transfer.A3,
            Start.DIY,
            fixed_code=254,
            destination_range=None,
        ),
        EffectKind.NATIVE_PAINT: EffectRoute(
            Transfer.A4,
            Start.DIY,
            fixed_code=254,
            destination_range=None,
        ),
    },
    native_presets=CEILING_NATIVE_PRESETS,
    lights=133,
    native_families={
        1: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, native_bodies.SUBTYPE),
        2: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, native_bodies.SUBTYPE),
        774: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
        797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, NATIVE_BODY_SUBTYPE),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
    },
    power_on_behaviour=True,
    rules=(
        Rule(
            "colour capabilities follow the test identity",
            cases=(
                Case((When(protocol_ids=frozenset({(1, 3)})),), _NATIVE_SECTIONS),
                Case((When(protocol_ids=frozenset({(1, 2)})),), _NATIVE_SECTIONS_RGB),
                Case((When(protocol_ids=frozenset({(1, 1)})),), _NATIVE_WHOLE),
                Case((_NATIVE_OWNER,), _NATIVE_SECTIONS),
            ),
            otherwise=_NATIVE_NO_COLOUR,
        ),
        Rule(
            "section brightness belongs to 1/2 and 1/3",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({(1, 2), (1, 3)})),),
                    {"caps.segment_brightness": True},
                ),
            ),
            otherwise={"caps.segment_brightness": False},
        ),
        Rule(
            "section reads follow the test identity",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({(1, 2), (1, 3)})),),
                    {"status": replace(_NATIVE_STATUS, bulk=_NATIVE_STATUS.bulk | {Read.SEGMENTS})},
                ),
                Case((When(protocol_ids=frozenset({(1, 1), (1, 2), (1, 3)})),), {"status": _NATIVE_STATUS}),
                Case(
                    (_NATIVE_OWNER,),
                    {
                        "status": replace(
                            _NATIVE_STATUS,
                            connect=(*_NATIVE_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_NATIVE_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        )
                    },
                ),
            ),
            otherwise={"status": _NATIVE_STATUS},
        ),
    ),
)

SYNTHETIC_MODELS = {model.sku: model for model in (HRGBIC, HEARLY, HPAGES, HVIDEO, PARTS, BULK, NATIVE)}
