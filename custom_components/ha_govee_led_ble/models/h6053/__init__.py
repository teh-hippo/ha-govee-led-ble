"""H6053 Flow light bars."""

from .. import status
from ..vocab import (
    BLUE,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GREEN,
    MUSIC_PALETTE,
    PAIRED_COLOUR,
    PART_COMMANDS,
    RED,
    SEGMENT_READS,
    STANDARD_CONFIRM,
    STANDARD_POLLED,
    BarMask,
    BrightnessRegister,
    Capability,
    Case,
    Clock,
    ConnectRead,
    EarlyBarCode,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    Outcome,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Part,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    segment_mask_pair,
)

_EARLY = frozenset({ProtocolId(1, 1)})
_STANDARD = frozenset({ProtocolId(2, 1)})
_PROTOCOL_IDS = _EARLY | _STANDARD
_CAPABILITIES = frozenset(
    {
        Capability.POWER,
        Capability.BRIGHTNESS,
        Capability.RGB,
        Capability.COLOUR_TEMP,
        Capability.SEGMENT_RGB,
        Capability.SEGMENT_COLOUR_TEMP,
        Capability.SCENE,
        Capability.MUSIC,
    }
)
_PART_CAPABILITIES = frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS})
_TARGETS = {target.name: target for target in BarMask}
_BASE_MODES = (
    MusicMode("energetic", MusicCode.energetic, colour_targets=_TARGETS),
    MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, colour_targets=_TARGETS),
    MusicMode("impact", MusicCode.impact, colour_targets=_TARGETS),
    MusicMode("spray", MusicCode.spray, colour_targets=_TARGETS),
)
_EXPANDED_MODES = (
    *_BASE_MODES,
    MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=(2, 8)),
    MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode("rainbow_ring", MusicCode.shiny_palette, MusicPreset(MUSIC_PALETTE, {}), palette_range=(6, 8)),
    MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
)
_EARLY_CODES = {
    "energetic": MusicModeOverride(code=EarlyBarCode.energetic),
    "rhythm": MusicModeOverride(code=EarlyBarCode.rhythm),
    "impact": MusicModeOverride(code=EarlyBarCode.impact),
    "spray": MusicModeOverride(code=EarlyBarCode.spray),
}
_BRIGHTNESS_REGISTER = BrightnessRegister(20, 254)
_PART_POLL = PolledRead(Read.PARTS, Clock.EVERY_POLL)
_CONNECT = (*status.connection_reads, ConnectRead(Read.PARTS))
_BARS = (tuple(range(1, 7)), tuple(range(7, 13)))
_SELECTOR_CODES = frozenset({4, 7, 9, 10, 13, 15, 16, 21, 22, 24, 29, 30})
_PAIRED_CONFIRM = {
    **STANDARD_CONFIRM,
    Capability.SEGMENT_RGB: Read.COLOUR_MODE,
    Capability.SEGMENT_COLOUR_TEMP: Read.COLOUR_MODE,
}

MODEL = Model(
    sku="H6053",
    identity=IdentityPolicy(protocol_ids=_PROTOCOL_IDS),
    capabilities=_CAPABILITIES,
    geometry=Geometry(sections=2),
    commands=StandardCommands(
        kelvin=KelvinRange(2200, 6500),
        repeats_section_levels=False,
        writers=Writers(
            part_mask=PART_COMMANDS.combined,
            swap_parts=PART_COMMANDS.swap,
        ),
    ),
    status=StandardStatus(part_mask_reply=True, queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY)),
    scenes=Scenes("h6053"),
    music=Music(),
    palette=PaletteSpec(
        families=(
            PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(1, "jumping", "Jumping", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(2, "blinking", "Blinking", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(5, "breathe", "Breathe", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(8, "stream", "Stream", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(9, "flow", "Flow", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(10, "chase", "Chase", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(11, "snow", "Snow", (PaletteSubstyle(0, "default", "Default"),)),
            PaletteFamily(13, "aurora", "Aurora", (PaletteSubstyle(0, "default", "Default"),)),
        ),
        combined_speed_min=1,
    ),
    rules=(
        Rule(
            "paired sections with levels at positive hardware and firmware",
            cases=(
                Case(
                    (When("1.00.12", "1.00.00"),),
                    Outcome(
                        capabilities=_CAPABILITIES | {Capability.SEGMENT_BRIGHTNESS},
                        geometry_sections=12,
                        commands_mask=StandardCommands.mask,
                        commands_writers_static_colour=Writers.static_colour,
                        status_segment_group_size=4,
                        status_connect=(*_CONNECT, *SEGMENT_READS),
                        status_polled=(*STANDARD_POLLED, _PART_POLL),
                        status_mode_pair_colour=False,
                        commands_kelvin_groups=_BARS,
                        status_kelvin_bars=_BARS,
                        confirm=STANDARD_CONFIRM,
                        parts=(
                            Part("left_bar", _BARS[0], 0, _PART_CAPABILITIES | {Capability.SEGMENT_BRIGHTNESS}),
                            Part(
                                "right_bar",
                                _BARS[1],
                                4,
                                _PART_CAPABILITIES | {Capability.SEGMENT_BRIGHTNESS},
                            ),
                        ),
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities=_CAPABILITIES,
                geometry_sections=2,
                commands_mask=segment_mask_pair,
                commands_writers_static_colour=PAIRED_COLOUR.static_colour,
                status_segment_group_size=None,
                status_connect=_CONNECT,
                status_polled=(*STANDARD_POLLED[:-1], _PART_POLL),
                status_mode_pair_colour=True,
                commands_kelvin_groups=(),
                status_kelvin_bars=(),
                confirm=_PAIRED_CONFIRM,
                parts=(
                    Part("left_bar", (1,), 0, _PART_CAPABILITIES),
                    Part("right_bar", (2,), 4, _PART_CAPABILITIES),
                ),
            ),
        ),
        Rule(
            "brightness register by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=_EARLY),),
                    Outcome(
                        commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
                        status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
                        commands_writers_brightness=EARLY_COMMANDS.brightness,
                    ),
                ),
            ),
            otherwise=Outcome(
                commands_brightness=StandardCommands.brightness,
                status_brightness_reply=StandardStatus.brightness_reply,
                commands_writers_brightness=Writers.brightness,
            ),
        ),
        Rule(
            "uploaded stock scenes",
            cases=(
                Case(
                    (When("1.01.00"),),
                    Outcome(
                        scenes_scene_formats=frozenset({0, 1}),
                        scenes_selector_codes=frozenset(),
                        scenes_uploads=True,
                    ),
                ),
            ),
            otherwise=Outcome(
                scenes_scene_formats=frozenset({0}),
                scenes_selector_codes=_SELECTOR_CODES,
                scenes_uploads=False,
            ),
        ),
        Rule(
            "music selectors by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=_EARLY),),
                    Outcome(
                        commands_writers_music_selector=PAIRED_COLOUR.legacy_music,
                        music_mode_overrides=_EARLY_CODES,
                    ),
                ),
            ),
            otherwise=Outcome(commands_writers_music_selector=PAIRED_COLOUR.music, music_mode_overrides={}),
        ),
        Rule(
            "four companion modes at firmware 1.08.00 on registered protocols",
            cases=(
                Case((When("1.08.00", protocol_ids=_PROTOCOL_IDS),), Outcome(music_modes=_EXPANDED_MODES)),
                Case((When(protocol_ids=_PROTOCOL_IDS),), Outcome(music_modes=_BASE_MODES)),
            ),
            otherwise=Outcome(music_modes=_EXPANDED_MODES),
        ),
        Rule(
            "normal palette transfer by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=_EARLY),),
                    Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
                ),
            ),
            otherwise=Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
        ),
    ),
)
