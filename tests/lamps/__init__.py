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

from custom_components.ha_govee_led_ble.models import status
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    CAMERA_CONTROLS,
    COLOUR_SEGMENTS,
    DIY_ROUTE,
    EARLY_COMMANDS,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_CONFIRM,
    STANDARD_MUSIC_MODES,
    STANDARD_PAINT,
    STANDARD_PALETTE,
    VERSION_READS,
    WHOLE_COLOUR,
    WIFI_VERSION_READS,
    WORKSHOP_ROUTE,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    DreamView,
    EffectKind,
    EffectRoute,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    NativeFamily,
    NativePreset,
    Outcome,
    Part,
    PartDialect,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Rule,
    Scenes,
    SizedPaletteVariant,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    Video,
    VideoMode,
    VideoSetting,
    VideoSettings,
    When,
    WhiteBalanceGains,
    WhiteBalanceScale,
    Writers,
)
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies, paired_colour, parts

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
_VIDEO_FOLDER = _catalogue_folder(
    lambda _data, path: all(tag in (path / f"{path.name}.ksy").read_text() for tag in ("dreamview", "video"))
)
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
_COMMANDS = StandardCommands(kelvin=_KELVIN)
_STATUS = StandardStatus(segment_group_size=3, retained_palette=True)
_MUSIC = Music(recipe=Recipe.RGBIC)
_LAYERED = replace(WORKSHOP_ROUTE, upload_reply="status")
_EFFECTS = {
    EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
    EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
    EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
    EffectKind.LAYERED: _LAYERED,
}

HRGBIC = Model(
    sku="HRGBIC",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(10, 1)})),
    capabilities=_CAPABILITIES,
    geometry=Geometry(sections=_SEGMENTS, lights=15, fit_layered=True),
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_RGBIC_FOLDER),
    effects=_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.RGBIC,
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), Outcome(scenes_scene_formats=frozenset({0, 1}))),),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
    ),
)

HEARLY = Model(
    sku="HEARLY",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(10, 1)})),
    capabilities=_CAPABILITIES,
    geometry=Geometry(sections=_SEGMENTS, lights=30, fit_layered=True),
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=Scenes(_EARLY_FOLDER),
    effects=_EFFECTS,
    paint=STANDARD_PAINT,
    palette=STANDARD_PALETTE,
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), Outcome(scenes_scene_formats=frozenset({0, 1}))),),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
    ),
)

HPAGES = Model(
    sku="HPAGES",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(2, 1), ProtocolId(3, 1)})),
    capabilities=_CAPABILITIES,
    geometry=Geometry(sections=_SEGMENTS, lights=15, fit_layered=True),
    commands=_COMMANDS,
    status=StandardStatus(retained_palette=True, queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY)),
    music=_MUSIC,
    scenes=Scenes(_PAGES_FOLDER),
    effects=_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.RGBIC,
    rules=(
        Rule(
            "segment read-back",
            cases=(
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({ProtocolId(3, 1)})),),
                    Outcome(status_segment_group_size=4),
                ),
            ),
            otherwise=Outcome(status_segment_group_size=3),
        ),
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.02"),), Outcome(scenes_scene_formats=frozenset({0, 1}))),),
            otherwise=Outcome(scenes_scene_formats=frozenset({0})),
        ),
    ),
)

PAIRED_MUSIC = replace(
    HPAGES,
    sku="HPAIR",
    identity=replace(HPAGES.identity, reads=()),
    capabilities=frozenset({Capability.MUSIC}),
    music=Music(modes=(MusicMode("rhythm", 3, colour_targets={"left": 1, "right": 16}),)),
    commands=replace(HPAGES.commands, writers=replace(HPAGES.commands.writers, music_selector=paired_colour.music)),
    status=replace(HPAGES.status, connect=(), polled=()),
    confirm={Capability.MUSIC: ACK},
    rules=(),
)

_VIDEO_PROTOCOLS = frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_EARLY = frozenset({ProtocolId(1, 1)})
_VIDEO_STANDARD = frozenset({ProtocolId(2, 1), ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_NEWER = frozenset({ProtocolId(3, 1), ProtocolId(4, 1)})
_VIDEO_CAPABILITIES = _CAPABILITIES | {Capability.VIDEO}
_VIDEO_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*status.connection_reads, *SEGMENT_READS),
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
    kelvin=_KELVIN,
    brightness=_VIDEO_REGISTER.to_wire,
    writers=Writers(
        brightness=EARLY_COMMANDS.brightness,
        static_colour=EARLY_COMMANDS.static_colour,
        music_selector=EARLY_COMMANDS.music_selector,
    ),
)
_VIDEO_STATUS_EARLY = replace(
    _VIDEO_STATUS,
    brightness_reply=_VIDEO_REGISTER.from_wire,
    queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY, segments=COLOUR_SEGMENTS),
)
_VIDEO_PALETTE = replace(DIY_ROUTE, destination_range=(1, 240))
_VIDEO_PALETTE_EARLY = EffectRoute(
    Transfer.EARLY,
    Start.DIY,
    destination_range=(1, 240),
)
HVIDEO = Model(
    sku="HVIDEO",
    identity=IdentityPolicy(protocol_ids=_VIDEO_PROTOCOLS, reads=(*VERSION_READS, *WIFI_VERSION_READS)),
    capabilities=_VIDEO_CAPABILITIES,
    geometry=Geometry(sections=_SEGMENTS),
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
                    Outcome(
                        capabilities=_VIDEO_CAPABILITIES,
                        commands=_COMMANDS,
                        status=_VIDEO_STATUS,
                        music=_VIDEO_MUSIC,
                        effects_palette=_VIDEO_PALETTE,
                        effects_palette_combined=_VIDEO_PALETTE,
                    ),
                ),
                Case(
                    (When(protocol_ids=_VIDEO_EARLY),),
                    Outcome(
                        capabilities=_VIDEO_CAPABILITIES - {Capability.SEGMENT_BRIGHTNESS},
                        commands=_VIDEO_COMMANDS_EARLY,
                        status=_VIDEO_STATUS_EARLY,
                        music=_VIDEO_EARLY_MUSIC,
                        effects_palette=_VIDEO_PALETTE_EARLY,
                        effects_palette_combined=_VIDEO_PALETTE_EARLY,
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities=frozenset({Capability.POWER}),
                commands=_VIDEO_COMMANDS_EARLY,
                status=_VIDEO_STATUS_EARLY,
                music=_VIDEO_EARLY_MUSIC,
                effects_palette=None,
                effects_palette_combined=None,
            ),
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
                    Outcome(
                        scenes_scene_formats=frozenset({0, 1}),
                        scenes_selector_codes=frozenset(),
                        scenes_uploads=True,
                        video_sound_effects=True,
                        effects_layered=_LAYERED,
                    ),
                ),
            ),
            otherwise=Outcome(
                scenes_scene_formats=frozenset({0}),
                scenes_selector_codes=frozenset({0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22}),
                scenes_uploads=False,
                video_sound_effects=False,
                effects_layered=None,
            ),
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
                    Outcome(video_registers_relative_brightness=True, video_registers_blank_screen=True),
                ),
            ),
            otherwise=Outcome(video_registers_relative_brightness=False, video_registers_blank_screen=False),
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
                    Outcome(video_registers_white_balance=True),
                ),
            ),
            otherwise=Outcome(video_registers_white_balance=False),
        ),
        Rule(
            "camera controls need a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), Outcome(controls=CAMERA_CONTROLS)),),
            otherwise=Outcome(controls=frozenset()),
        ),
        Rule(
            "DreamView needs a known command language",
            cases=(Case((When(protocol_ids=_VIDEO_PROTOCOLS),), Outcome(dreamview_enabled=True)),),
            otherwise=Outcome(dreamview_enabled=False),
        ),
        Rule(
            "the group shares brightness on the qualified test identity",
            cases=(Case((When("1.09.00", "3.02.01"),), Outcome(dreamview_same_brightness=True)),),
            otherwise=Outcome(dreamview_same_brightness=False),
        ),
    ),
    default_effect_families=frozenset({"video"}),
)

assert HVIDEO.video is not None
BORDER_VIDEO = replace(
    HVIDEO,
    rules=(),
    video=replace(
        HVIDEO.video,
        registers=frozenset({VideoSetting.BLACK_BORDER, VideoSetting.BLANK_SCREEN}),
        blank_screen_timer_choices=BlankScreenTimerChoices(),
    ),
    pacing=replace(HVIDEO.pacing, reply=0.02, read=0.02),
)

assert HVIDEO.video is not None
DIRECT_VIDEO = replace(
    HVIDEO,
    rules=(),
    video=replace(
        HVIDEO.video,
        white_balance=WhiteBalanceScale.DIRECT_POSITION,
        registers=frozenset({VideoSetting.WHITE_BALANCE}),
    ),
    pacing=replace(HVIDEO.pacing, reply=0.02, read=0.02),
)

# A panel (part 0, the last segment, dimmed with the lamp) and a ring (part 1, the rest, dimmed by its segments);
# its gradual register is a switch, with no camera.
PARTS = Model(
    sku="HPART",
    identity=IdentityPolicy(protocol_ids=frozenset()),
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
    geometry=Geometry(sections=_SEGMENTS),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(segment_group_size=3),
    parts=(
        Part("panel", (_SEGMENTS,), 0, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})),
        Part("ring", _RING, 1, frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})),
    ),
    controls=frozenset({Control.GRADUAL}),
)

INDEXED_PARTS = replace(
    PARTS,
    sku="HINDEXED",
    identity=replace(PARTS.identity, reads=()),
    capabilities=frozenset({Capability.POWER}),
    geometry=Geometry(sections=3),
    parts=(Part("bottom", (1,), 0), Part("middle", (2,), 1), Part("top", (3,), 2)),
    commands=replace(PARTS.commands, writers=Writers(part_enable=parts.indexed_enable)),
    status=StandardStatus(
        connect=(ConnectRead(Read.PARTS, optional=True),), polled=(), part_dialect=PartDialect.INDEXED
    ),
    controls=frozenset(),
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
_NATIVE_COMMANDS = StandardCommands(kelvin=KelvinRange(2700, 6500))
_NATIVE_CAPABILITIES = frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.SCENE})
_NATIVE_WHOLE_CAPABILITIES = _NATIVE_CAPABILITIES | {Capability.RGB, Capability.COLOUR_TEMP}
_NATIVE_SECTION_CAPABILITIES = _NATIVE_WHOLE_CAPABILITIES | {
    Capability.SEGMENT_RGB,
    Capability.SEGMENT_COLOUR_TEMP,
}
_NATIVE_BASE = Outcome(
    capabilities=_NATIVE_CAPABILITIES,
    geometry_sections=_NATIVE_SEGMENTS,
    commands_writers=Writers(),
    status=_NATIVE_STATUS,
)
_NATIVE_WHOLE = replace(
    _NATIVE_BASE,
    capabilities=_NATIVE_WHOLE_CAPABILITIES,
    geometry_sections=1,
    commands_writers=Writers(static_colour=WHOLE_COLOUR),
    parts=(Part("panel", (), 0, frozenset({Capability.BRIGHTNESS})), Part("ring", (), 1)),
)
_NATIVE_SECTIONS = replace(
    _NATIVE_WHOLE,
    capabilities=_NATIVE_SECTION_CAPABILITIES,
    geometry_sections=_NATIVE_SEGMENTS,
    commands_writers=Writers(),
    parts=_NATIVE_PARTS,
)
_NATIVE_SECTIONS_RGB = replace(
    _NATIVE_SECTIONS,
    capabilities=_NATIVE_SECTION_CAPABILITIES - {Capability.SEGMENT_COLOUR_TEMP},
    parts=tuple(replace(part, capabilities=part.capabilities - {Capability.COLOUR_TEMP}) for part in _NATIVE_PARTS),
)
_NATIVE_NO_COLOUR = replace(
    _NATIVE_WHOLE,
    capabilities=_NATIVE_CAPABILITIES,
    geometry_sections=_NATIVE_SEGMENTS,
    commands_writers=Writers(),
    parts=(Part("panel", (), 0), Part("ring", (), 1)),
)
_NATIVE_OWNER = When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"}))
NATIVE = Model(
    sku="HNATIVE",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})),
    capabilities=_NATIVE_CAPABILITIES,
    geometry=Geometry(sections=_NATIVE_SEGMENTS, lights=133),
    commands=_NATIVE_COMMANDS,
    status=_NATIVE_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.BRIGHTNESS: ACK},
    scenes=Scenes(_NATIVE_FOLDER),
    effects={
        EffectKind.NATIVE_DIY: EffectRoute(
            Transfer.BYTE_INDEX,
            Start.DIY,
            fixed_code=254,
            destination_range=None,
        ),
        EffectKind.NATIVE_PAINT: EffectRoute(
            Transfer.WORD_INDEX,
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
    native_families={
        1: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, native_bodies.SUBTYPE),
        2: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, native_bodies.SUBTYPE),
        774: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
        797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
        798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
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
                    Outcome(capabilities_segment_brightness=True),
                ),
            ),
            otherwise=Outcome(capabilities_segment_brightness=False),
        ),
        Rule(
            "section reads follow the test identity",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    Outcome(status=replace(_NATIVE_STATUS, bulk=_NATIVE_STATUS.bulk | {Read.SEGMENTS})),
                ),
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    Outcome(status=_NATIVE_STATUS),
                ),
                Case(
                    (_NATIVE_OWNER,),
                    Outcome(
                        status=replace(
                            _NATIVE_STATUS,
                            connect=(*_NATIVE_STATUS.connect, ConnectRead(Read.SEGMENTS)),
                            polled=(*_NATIVE_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
                        )
                    ),
                ),
            ),
            otherwise=Outcome(status=_NATIVE_STATUS),
        ),
    ),
)

ACCUMULATION = replace(
    NATIVE,
    sku="HACCUMULATION",
    rules=(),
    effects={EffectKind.ACCUMULATION: replace(DIY_ROUTE, fixed_code=254)},
    native_families={3: NativeFamily(EffectKind.ACCUMULATION, Transfer.BYTE_INDEX, native_bodies.SUBTYPE)},
    native_presets=tuple(
        NativePreset(
            index, f"Accumulation {index + 1}", 3, native_bodies.AccumulationBody(50, 1, bool(index), MUSIC_PALETTE)
        )
        for index in range(2)
    ),
)

SIZED_PALETTE = replace(
    HRGBIC,
    effects={EffectKind.SIZED_PALETTE: replace(DIY_ROUTE, fixed_code=254)},
    native_families={
        7: NativeFamily(
            EffectKind.SIZED_PALETTE,
            Transfer.BYTE_INDEX,
            native_bodies.SUBTYPE,
            (SizedPaletteVariant(0, "Blend", 1), SizedPaletteVariant(4, "Sweep", 2)),
        )
    },
)

SYNTHETIC_MODELS = {model.sku: model for model in (HRGBIC, HEARLY, HPAGES, HVIDEO, PARTS, BULK, NATIVE)}
