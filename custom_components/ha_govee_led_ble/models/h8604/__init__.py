"""H8604 Smart AI Sync Box."""

from .. import effects, scenes, status
from ..vocab import (
    FLAGGED_COLOUR_QUERY,
    MOVIE,
    PHYSICAL_IC_PAINT,
    POWER_ON_STATE_QUERY,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    VERSION_READS,
    WIFI_VERSION_READS,
    BlankScreenPolicy,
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
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Video,
    VideoSetting,
    VideoSettings,
    When,
    Writers,
)
from . import music

MODEL = Model(
    sku="H8604",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(3, 1)}),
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
    geometry=Geometry(sections=14, lights=90),
    scenes=Scenes("h8604", operations=scenes.operations_with_all_layered_formats),
    music=Music(modes=STANDARD_MUSIC_MODES),
    dreamview=DreamView(max_members=None, enabled=True, same_brightness=True, module_addressed=True),
    palette=STANDARD_PALETTE,
    paint=PHYSICAL_IC_PAINT,
    effects=effects.editor_routes,
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000), writers=Writers(music_selector=music.selector)),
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
    video=Video(
        modes=(MOVIE,),
        hdmi=True,
        authoring_defaults=VideoSettings(whole_screen=True, saturation=100),
        brightness_zones=("left", "top", "right", "bottom"),
        sound_effects=True,
        blank_screen=BlankScreenPolicy(1, 30, 0),
        registers=frozenset(
            {
                VideoSetting.BLACK_BORDER,
                VideoSetting.BLANK_SCREEN,
                VideoSetting.RELATIVE_BRIGHTNESS,
                VideoSetting.HDMI_INPUT,
                VideoSetting.HDMI_BOX_LIGHT,
                VideoSetting.VIDEO_SENSITIVITY,
                VideoSetting.COLOUR_CALIBRATION,
            }
        ),
    ),
    rules=(
        Rule(
            "HDMI HDR calibration and independent saturation",
            cases=(
                Case(
                    (When(wifi_firmware_at_least="2.02.11", wifi_hardware_one_of=frozenset({"2.01.11"})),),
                    Outcome(video_hdmi_hdr=True),
                ),
            ),
            otherwise=Outcome(video_hdmi_hdr=False),
        ),
    ),
)
