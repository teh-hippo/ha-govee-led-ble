"""H6099 TV Backlight 3 Lite."""

from .. import effects, scenes, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    GAME,
    MOVIE,
    PHYSICAL_IC_PAINT,
    POWER_ON_STATE_QUERY,
    SEGMENT_READS,
    STANDARD_PALETTE,
    VERSION_READS,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Capability,
    Case,
    ConnectRead,
    Control,
    DreamView,
    Geometry,
    KelvinRange,
    Model,
    Music,
    Outcome,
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
    WhiteBalanceScale,
)

MODEL = Model(
    sku="H6099",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.VIDEO,
        }
    ),
    geometry=Geometry(sections=14, lights=50, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(
            *VERSION_READS,
            ConnectRead(Read.WIFI_FIRMWARE, optional=True),
            ConnectRead(Read.PHYSICAL_IC_COUNT),
            *status.connection_reads,
            *SEGMENT_READS,
        ),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY, power_on_behaviour=POWER_ON_STATE_QUERY),
    ),
    scenes=Scenes("h6099", operations=scenes.operations_with_all_layered_formats),
    effects=effects.editor_routes,
    music=Music(
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(
            scaled_piano=True, scaled_day_and_night=True, positional_day_and_night=True, energetic_companion=True
        ),
    ),
    dreamview=DreamView(max_members=7, enabled=True, same_brightness=True, module_addressed=True),
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    video=Video(
        modes=(MOVIE, GAME),
        white_balance=WhiteBalanceScale.DIRECT_POSITION,
        brightness_zones=("left", "top", "right", "bottom"),
        blank_screen=BlankScreenPolicy(2, 10, 120),
        blank_screen_timer_choices=BlankScreenTimerChoices(),
        sound_effects=True,
        registers=frozenset({VideoSetting.WHITE_BALANCE, VideoSetting.RELATIVE_BRIGHTNESS, VideoSetting.BLANK_SCREEN}),
        layout=VideoLayout.PICTURE_CAPTURE_NORMALISED,
    ),
    controls=frozenset(
        {
            Control.POWER_ON_BEHAVIOUR,
            Control.GRADUAL,
            Control.STRIP_DIRECTION,
            Control.CAMERA_POSITION,
            Control.CAMERA_STATUS,
        }
    ),
    installation_diagrams=True,
    rules=(
        Rule(
            "black-border removal requires Wi-Fi firmware 1.00.11",
            cases=(
                Case(
                    (When(wifi_firmware_at_least="1.00.11"),),
                    Outcome(video_registers_black_border=True),
                ),
            ),
            otherwise=Outcome(video_registers_black_border=False),
        ),
    ),
)
