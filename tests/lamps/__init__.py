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
    CAMERA_CONTROLS,
    COLOUR_MODE_1,
    COLOUR_SEGMENTS,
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
    STANDARD_MUSIC_MODES,
    STANDARD_PAINT,
    STANDARD_PALETTE,
    STATE_READS,
    VERSION_READS,
    WHOLE_COLOUR,
    WIFI_VERSION_READS,
    YELLOW,
    BlankScreenPolicy,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    DreamView,
    EffectKind,
    EffectRoute,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    NativeFamily,
    NativePreset,
    Part,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    SceneGeometry,
    Scenes,
    SceneType,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    Video,
    VideoMode,
    VideoSettings,
    When,
    WhiteBalanceGains,
    Writers,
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
_NATIVE_FOLDER = _catalogue_folder(
    lambda data, _path: any(
        scene.get("scene_type") == 5 and "layer_speeds" in scene.get("speed", {}) for scene in data["effects"]
    )
)

_SEGMENTS = 15
_RING = tuple(range(1, _SEGMENTS))
_KELVIN = KelvinRange(2000, 9000)
_CAPABILITIES = frozenset(
    {
        Capability.POWER,
        Capability.BRIGHTNESS,
        Capability.RGB,
        Capability.COLOUR_TEMP,
        Capability.SCENE,
        Capability.MUSIC,
        Capability.SEGMENT_RGB,
        Capability.SEGMENT_BRIGHTNESS,
        Capability.SEGMENT_COLOUR_TEMP,
    }
)
_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)
_STATUS = StandardStatus(segment_group_size=3, retained_palette=True)
_MUSIC = Music(
    modes=(
        *STANDARD_MUSIC_MODES,
        MusicMode(
            "separation",
            0x32,
            MusicPreset((ORANGE, RED, YELLOW, BLUE, GREEN), {"point": 1, "gradient": 1, "speed": 94}),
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
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE,
                {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7},
            ),
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 0, "piece_len": 1, "piece_num": 5, "speed": 80}),
        ),
        MusicMode(
            "day_and_night",
            0x37,
            MusicPreset(MUSIC_PALETTE, {"piece_count": 1, "speed": 10, "gradient": 0}),
        ),
        MusicMode(
            "bloom",
            0x30,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            supports_calm=True,
        ),
        MusicMode(
            "shiny",
            0x31,
            MusicPreset(
                (RED, ORANGE, YELLOW, GREEN, BLUE),
                {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10},
            ),
            supports_calm=True,
        ),
    )
)

HRGBIC = Model(
    sku="HRGBIC",
    protocol_ids=frozenset({ProtocolId(10, 1)}),
    capabilities=_CAPABILITIES,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_RGBIC_FOLDER, geometry=SceneGeometry(physical_ic_count=15)),
    effects=STANDARD_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(15),
    lights=15,
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

HEARLY = Model(
    sku="HEARLY",
    protocol_ids=frozenset({ProtocolId(10, 1)}),
    capabilities=_CAPABILITIES,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_EARLY_FOLDER, geometry=SceneGeometry(physical_ic_count=30)),
    effects=STANDARD_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    lights=30,
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

HPAGES = Model(
    sku="HPAGES",
    protocol_ids=frozenset({ProtocolId(2, 1), ProtocolId(3, 1)}),
    capabilities=_CAPABILITIES,
    commands=_COMMANDS,
    status=StandardStatus(retained_palette=True, queries=Queries(colour_mode=COLOUR_MODE_1)),
    music=_MUSIC,
    scenes=Scenes(_PAGES_FOLDER, geometry=SceneGeometry(physical_ic_count=15)),
    effects=STANDARD_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(15),
    lights=15,
    rules=(
        Rule(
            "segment read-back",
            cases=(
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({ProtocolId(3, 1)})),),
                    {"status.segment_group_size": 4},
                ),
            ),
            otherwise={"status.segment_group_size": 3},
        ),
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.02"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)

_VIDEO_PROTOCOLS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_EARLY = frozenset({ProtocolId(1, 1)})
_VIDEO_STANDARD = frozenset({ProtocolId(2, 1), ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_NEWER = frozenset({ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_CAPABILITIES = _CAPABILITIES | {Capability.VIDEO}
_VIDEO_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, *WIFI_VERSION_READS, *STATE_READS, *SEGMENT_READS),
)
_VIDEO_MUSIC = Music(modes=STANDARD_MUSIC_MODES, sensitivity_max=100)
_VIDEO_EARLY_MUSIC = Music(
    modes=(
        MusicMode("energetic", 0x00, colour_modes=(), default_colour_mode=None),
        MusicMode("rhythm", 0x05, supports_calm=True),
        MusicMode("spectrum", 0x03),
        MusicMode("rolling", 0x02),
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
_VIDEO_STATUS_EARLY = replace(
    _VIDEO_STATUS,
    queries=Queries(colour_mode=COLOUR_MODE_1, segments=COLOUR_SEGMENTS),
)
_VIDEO_PALETTE = replace(DIY_ROUTE, destination_range=(1, 240))
_VIDEO_PALETTE_EARLY = EffectRoute(
    Transfer.A1,
    Start.DIY,
    destination_range=(1, 240),
)
HVIDEO = Model(
    sku="HVIDEO",
    protocol_ids=_VIDEO_PROTOCOLS,
    capabilities=_VIDEO_CAPABILITIES,
    commands=_COMMANDS,
    status=_VIDEO_STATUS,
    scenes=Scenes(_VIDEO_FOLDER),
    palette=STANDARD_PALETTE,
    effects={EffectKind.PALETTE: _VIDEO_PALETTE},
    video=Video(
        modes=(VideoMode("movie", 0), VideoMode("game", 1)),
        authoring_defaults=VideoSettings(whole_screen=True),
        white_balance=(
            WhiteBalanceGains(7, 10),
            WhiteBalanceGains(8, 8),
            WhiteBalanceGains(9, 5),
            WhiteBalanceGains(10, 8),
            WhiteBalanceGains(10, 6),
            WhiteBalanceGains(11, 6),
            WhiteBalanceGains(12, 7),
            WhiteBalanceGains(12, 6),
            WhiteBalanceGains(13, 5),
            WhiteBalanceGains(13, 3),
            WhiteBalanceGains(14, 5),
            WhiteBalanceGains(14, 3),
            WhiteBalanceGains(15, 4),
            WhiteBalanceGains(15, 3),
            WhiteBalanceGains(16, 5),
            WhiteBalanceGains(16, 4),
            WhiteBalanceGains(16, 3),
            WhiteBalanceGains(18, 6),
            WhiteBalanceGains(18, 4),
            WhiteBalanceGains(21, 5),
        ),
        brightness_zones=("left", "top", "right", "bottom"),
        blank_screen=BlankScreenPolicy(2, 10, 120),
    ),
    dreamview=DreamView(max_members=5),
    rules=(
        Rule(
            "command language",
            cases=(
                Case(
                    (When(protocol_ids=_VIDEO_STANDARD),),
                    {
                        "capabilities": _VIDEO_CAPABILITIES,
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
                        "capabilities": _VIDEO_CAPABILITIES - {Capability.SEGMENT_BRIGHTNESS},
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
                "capabilities": frozenset({Capability.POWER}),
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
                        When(
                            "1.06.01",
                            "1.00.00",
                            hardware_below="2.00.00",
                            protocol_ids=_VIDEO_EARLY | frozenset({ProtocolId(2, 1)}),
                        ),
                        When(
                            "1.07.02",
                            "3.00.00",
                            hardware_below="3.04.00",
                            protocol_ids=_VIDEO_EARLY | frozenset({ProtocolId(2, 1)}),
                        ),
                        When(
                            "1.07.02",
                            "3.05.00",
                            hardware_below="4.00.00",
                            protocol_ids=_VIDEO_EARLY | frozenset({ProtocolId(2, 1)}),
                        ),
                        When(protocol_ids=_VIDEO_NEWER),
                    ),
                    {
                        "scenes.scene_formats": frozenset({0, 1}),
                        "scenes.selector_codes": frozenset(),
                        "scenes.uploads": True,
                        "video.sound_effects": True,
                        "effects.layered": LAYERED_ROUTE,
                    },
                ),
            ),
            otherwise={
                "scenes.scene_formats": frozenset({0}),
                "scenes.selector_codes": frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}),
                "scenes.uploads": False,
                "video.sound_effects": False,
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
                    {"video.registers.relative_brightness": True, "video.registers.blank_screen": True},
                ),
            ),
            otherwise={"video.registers.relative_brightness": False, "video.registers.blank_screen": False},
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
                    {"video.registers.white_balance": True},
                ),
            ),
            otherwise={"video.registers.white_balance": False},
        ),
        Rule(
            "camera controls need a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), {"controls": CAMERA_CONTROLS}),),
            otherwise={"controls": frozenset()},
        ),
        Rule(
            "DreamView needs a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), {"dreamview.enabled": True}),),
            otherwise={"dreamview.enabled": False},
        ),
        Rule(
            "the group shares brightness on the qualified test identity",
            cases=(Case((When("1.09.00", "3.02.01"),), {"dreamview.same_brightness": True}),),
            otherwise={"dreamview.same_brightness": False},
        ),
    ),
    default_effect_families=frozenset({"video"}),
)

# A panel (part 0, the last segment, dimmed with the lamp) and a ring (part 1, the rest, dimmed by its segments);
# its gradual register is a switch, with no camera.
PARTS = Model(
    sku="HPART",
    protocol_ids=frozenset(),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
        }
    ),
    commands=StandardCommands(segments=_SEGMENTS, kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(segment_group_size=3),
    parts=(
        Part("panel", (_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
        Part("ring", _RING, 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})),
    ),
    controls=frozenset({Control.GRADUAL}),
)

BULK = replace(
    PARTS,
    sku="HBULK",
    status=replace(PARTS.status, bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS})),
    controls=PARTS.controls | {Control.POWER_ON_BEHAVIOUR},
)

_NATIVE_SEGMENTS = 13
_NATIVE_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(
        *VERSION_READS,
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
    Part("panel", (_NATIVE_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
    Part("ring", tuple(range(1, _NATIVE_SEGMENTS)), 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP})),
)
_NATIVE_COMMANDS = StandardCommands(segments=_NATIVE_SEGMENTS, kelvin=KelvinRange(2700, 6500))
_NATIVE_CAPABILITIES = frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE})
_NATIVE_WHOLE_CAPABILITIES = _NATIVE_CAPABILITIES | {Capability.RGB, Capability.COLOUR_TEMP}
_NATIVE_SECTION_CAPABILITIES = _NATIVE_WHOLE_CAPABILITIES | {
    Capability.SEGMENT_RGB,
    Capability.SEGMENT_COLOUR_TEMP,
}
_NATIVE_BASE: dict[str, Any] = {
    "capabilities": _NATIVE_CAPABILITIES,
    "commands": _NATIVE_COMMANDS,
    "status": _NATIVE_STATUS,
}
_NATIVE_WHOLE: dict[str, Any] = {
    **_NATIVE_BASE,
    "capabilities": _NATIVE_WHOLE_CAPABILITIES,
    "commands": replace(_NATIVE_COMMANDS, segments=1, writers=Writers(static_colour=WHOLE_COLOUR)),
    "parts": (Part("panel", (), 0, frozenset({Capability.BRIGHTNESS})), Part("ring", (), 1)),
}
_NATIVE_SECTIONS: dict[str, Any] = {
    **_NATIVE_WHOLE,
    "capabilities": _NATIVE_SECTION_CAPABILITIES,
    "commands": _NATIVE_COMMANDS,
    "parts": _NATIVE_PARTS,
}
_NATIVE_SECTIONS_RGB: dict[str, Any] = {
    **_NATIVE_SECTIONS,
    "capabilities": _NATIVE_SECTION_CAPABILITIES - {Capability.SEGMENT_COLOUR_TEMP},
    "parts": tuple(replace(part, capabilities=part.capabilities - {Capability.COLOUR_TEMP}) for part in _NATIVE_PARTS),
}
_NATIVE_NO_COLOUR: dict[str, Any] = {
    **_NATIVE_WHOLE,
    "capabilities": _NATIVE_CAPABILITIES,
    "commands": _NATIVE_COMMANDS,
    "parts": (Part("panel", (), 0), Part("ring", (), 1)),
}
_NATIVE_OWNER = When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"}))
NATIVE = Model(
    sku="HNATIVE",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
    capabilities=_NATIVE_BASE["capabilities"],
    commands=_NATIVE_COMMANDS,
    status=_NATIVE_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},
    scenes=Scenes(_NATIVE_FOLDER),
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
    native_presets=(
        NativePreset(
            1,
            "Test native DIY",
            797,
            native_bodies.DiyBody((native_bodies.SingleParameterLayer(8, 50, MUSIC_PALETTE),), ((0, 0, 255),), 15),
        ),
        NativePreset(
            2,
            "Test native paint",
            774,
            native_bodies.PaintBody((native_bodies.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
        ),
    ),
    lights=133,
    native_families={
        1: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, native_bodies.SUBTYPE),
        2: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, native_bodies.SUBTYPE),
        774: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
        797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, NATIVE_BODY_SUBTYPE),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, NATIVE_BODY_SUBTYPE),
    },
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    rules=(
        Rule(
            "colour capabilities follow the test identity",
            cases=(
                Case((When(protocol_ids=frozenset({ProtocolId(1, 3)})),), _NATIVE_SECTIONS),
                Case((When(protocol_ids=frozenset({ProtocolId(1, 2)})),), _NATIVE_SECTIONS_RGB),
                Case((When(protocol_ids=frozenset({ProtocolId(1, 1)})),), _NATIVE_WHOLE),
                Case((_NATIVE_OWNER,), _NATIVE_SECTIONS),
            ),
            otherwise=_NATIVE_NO_COLOUR,
        ),
        Rule(
            "section brightness belongs to 1/2 and 1/3",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    {"capabilities.segment_brightness": True},
                ),
            ),
            otherwise={"capabilities.segment_brightness": False},
        ),
        Rule(
            "section reads follow the test identity",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    {"status": replace(_NATIVE_STATUS, bulk=_NATIVE_STATUS.bulk | {Read.SEGMENTS})},
                ),
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    {"status": _NATIVE_STATUS},
                ),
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
