"""H6097 TV Backlight 3 Lite."""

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
    ConnectRead,
    Control,
    DreamView,
    Geometry,
    KelvinRange,
    Model,
    Music,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    RgbicMusicOptions,
    Scenes,
    StandardCommands,
    StandardStatus,
    Video,
    VideoLayout,
    VideoSetting,
    WhiteBalanceScale,
)

MODEL = Model(
    sku="H6097",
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
    geometry=Geometry(sections=14, lights=24, fit_layered=True),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000),
        brightness_groups=((1, 2, 3), (4, 5, 6, 7), (8, 9, 10), (11, 12, 13, 14)),
    ),
    status=StandardStatus(
        segment_group_size=4,
        mode_kelvin_over_segments=True,
        connect=(
            *VERSION_READS,
            ConnectRead(Read.PHYSICAL_IC_COUNT),
            *status.connection_reads,
            *SEGMENT_READS,
        ),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY, power_on_behaviour=POWER_ON_STATE_QUERY),
    ),
    scenes=Scenes("h6097", operations=scenes.operations_with_all_layered_formats),
    effects=effects.editor_routes,
    music=Music(
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(
            scaled_piano=True,
            scaled_day_and_night=True,
            positional_day_and_night=True,
            zero_fountain_pieces=True,
            energetic_companion=True,
        ),
        companion_sensitivity_only=True,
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
        registers=frozenset(
            {
                VideoSetting.WHITE_BALANCE,
                VideoSetting.RELATIVE_BRIGHTNESS,
                VideoSetting.BLANK_SCREEN,
                VideoSetting.BLACK_BORDER,
            }
        ),
        layout=VideoLayout.PICTURE_CAPTURE_CLAMPED,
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
)
