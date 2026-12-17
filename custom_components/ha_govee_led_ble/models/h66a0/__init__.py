"""H66A0 TV backlight."""

from .. import scenes, status
from ..vocab import (
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GAME,
    MOVIE,
    MUSIC_PALETTE,
    PHYSICAL_IC_PAINT,
    POWER_ON_STATE_QUERY,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STRIP_NON_MUSIC_FAMILIES,
    VERSION_READS,
    WIFI_VERSION_READS,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Capability,
    Case,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    DreamView,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    Outcome,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    RgbicMusicOptions,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Video,
    VideoLayout,
    VideoSetting,
    When,
)

_FIRST = PaletteSubstyle(0, "first", "First")
_SECOND = PaletteSubstyle(1, "second", "Second")
MODEL = Model(
    sku="H66A0",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.VIDEO,
            Capability.MUSIC,
            Capability.SCENE,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
        }
    ),
    geometry=Geometry(sections=14, lights=90),
    layered_recipe=Recipe.GROUPED_METEORS,
    scenes=Scenes("h66a0", operations=scenes.operations_with_all_layered_formats),
    dreamview=DreamView(max_members=None, enabled=True, same_brightness=True, module_addressed=True),
    music=Music(
        companion_sensitivity_only=True,
        modes=(
            *STANDARD_MUSIC_MODES,
            MusicMode(
                "splash", CountedPaletteMusic.CameraMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "spring", CountedPaletteMusic.CameraMode.spring, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "painting",
                CountedPaletteMusic.CameraMode.painting,
                MusicPreset(MUSIC_PALETTE, {"colour_change": CountedPaletteMusic.ColourChange.multi}),
                parameters={"colour_change": MusicParameterSpec.choice(CountedPaletteMusic.ColourChange.multi)},
                counted_palette=True,
            ),
            MusicMode(
                "beat",
                CountedPaletteMusic.CameraMode.beat,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.BeatDirection.clockwise}),
                parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.BeatDirection.clockwise)},
                counted_palette=True,
            ),
            MusicMode(
                "windmill",
                CountedPaletteMusic.CameraMode.windmill,
                MusicPreset(MUSIC_PALETTE, {}),
                palette_range=(2, 8),
                counted_palette=True,
            ),
            MusicMode(
                "flowing_light",
                CountedPaletteMusic.CameraMode.flowing_light,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.FlowDirection.right}),
                parameters={"direction": MusicParameterSpec.choice(CountedPaletteMusic.FlowDirection.right)},
                counted_palette=True,
            ),
        ),
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(
            scaled_piano=True, scaled_day_and_night=True, zero_fountain_pieces=True, include_shiny=False
        ),
        mode_overrides={"energetic": MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")},
    ),
    paint=PHYSICAL_IC_PAINT,
    palette=PaletteSpec(
        families=(
            *STRIP_NON_MUSIC_FAMILIES,
            PaletteFamily(37, "fill", "Fill", (_FIRST,), supports_multi=False),
            PaletteFamily(38, "confrontation", "Confrontation", (_FIRST, _SECOND), supports_multi=False),
            PaletteFamily(39, "stretch", "Stretch", (_FIRST,), supports_multi=False),
            PaletteFamily(40, "halo", "Halo", (_FIRST, _SECOND), supports_multi=False),
        ),
        combined_speed_min=1,
    ),
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.PAINTED: EDITOR_ROUTE,
        EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE,
    },
    video=Video(
        modes=(MOVIE, GAME),
        layout=VideoLayout.FOUR_STYLE,
        brightness_zones=("left", "top", "right", "bottom"),
        preserve_edge_pair=True,
        sound_effects=True,
        blank_screen=BlankScreenPolicy(2, 10, 300),
        blank_screen_timer_choices=BlankScreenTimerChoices(low_brightness=(*range(10, 60), *range(60, 301, 60))),
        registers=frozenset(
            {
                VideoSetting.HDR_CONTRAST,
                VideoSetting.BLACK_BORDER,
                VideoSetting.BLANK_SCREEN,
                VideoSetting.RELATIVE_BRIGHTNESS,
            }
        ),
    ),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(
            *VERSION_READS,
            *WIFI_VERSION_READS,
            ConnectRead(Read.PHYSICAL_IC_COUNT),
            *status.connection_reads,
            *SEGMENT_READS,
        ),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY, power_on_behaviour=POWER_ON_STATE_QUERY),
    ),
    controls=frozenset({Control.GRADUAL, Control.POWER_ON_BEHAVIOUR}),
    rules=(
        Rule(
            "older white balance calibration",
            cases=(
                Case(
                    (When(wifi_firmware_below="1.00.22", wifi_hardware_one_of=frozenset({"6.01.00"})),),
                    Outcome(calibrate_white_balance=True),
                ),
            ),
            otherwise=Outcome(calibrate_white_balance=False),
        ),
        Rule(
            "read white balance calibration status",
            cases=(Case((When(wifi_firmware_at_least="1.01.16"),), Outcome(controls_white_balance_calibrated=True)),),
            otherwise=Outcome(controls_white_balance_calibrated=False),
        ),
    ),
)
