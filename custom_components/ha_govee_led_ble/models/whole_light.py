"""Independent whole-light controller rules for original and companion protocols."""

from collections.abc import Mapping
from types import MappingProxyType

from .status import InlineMusic
from .vocab import (
    ACK,
    COMPANION_WHOLE_COLOUR,
    EARLY_COMMANDS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_WHOLE_COLOUR,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    SINGLE_WHOLE_MUSIC,
    STANDARD_CONFIRM,
    WHOLE_MUSIC,
    BrightnessRegister,
    Capability,
    Case,
    EffectKind,
    Evidence,
    Outcome,
    ProtocolId,
    Read,
    Rule,
    When,
    WholeColourLayout,
    Writers,
    brightness_percent,
)

_PROTOCOL_IDS = frozenset({ProtocolId(10, 1), ProtocolId(10, 2)})
_MATCH_PROTOCOL = When(protocol_ids=_PROTOCOL_IDS)
_STANDARD_WRITERS = Writers()
_BRIGHTNESS_REGISTER = BrightnessRegister(6, 254)
COLOUR_CONFIRM = MappingProxyType(
    {**STANDARD_CONFIRM, Capability.RGB: Read.COLOUR_MODE, Capability.COLOUR_TEMP: Read.COLOUR_MODE}
)


brightness = Rule(
    "brightness scale by protocol ID",
    cases=(
        Case(
            (_MATCH_PROTOCOL,),
            Outcome(
                commands_brightness=brightness_percent,
                status_brightness_reply=brightness_percent,
                commands_writers_brightness=_STANDARD_WRITERS.brightness,
            ),
        ),
    ),
    otherwise=Outcome(
        commands_brightness=_BRIGHTNESS_REGISTER.to_wire,
        status_brightness_reply=_BRIGHTNESS_REGISTER.from_wire,
        commands_writers_brightness=EARLY_COMMANDS.brightness,
    ),
)

colour_write = Rule(
    "the advertised colour picker supplies its Kelvin tint as direct RGB",
    cases=(Case((_MATCH_PROTOCOL,), Outcome(commands_writers_static_colour=COMPANION_WHOLE_COLOUR)),),
    otherwise=Outcome(commands_writers_static_colour=FLAGGED_WHOLE_COLOUR),
)

colour_reply = Rule(
    "whole-light colour reply by product type",
    cases=(Case((_MATCH_PROTOCOL,), Outcome(status_mode_colour_layout=WholeColourLayout.SIGNED_KELVIN)),),
    otherwise=Outcome(status_mode_colour_layout=WholeColourLayout.FLAGGED),
)

palette_transfer = Rule(
    "palette DIY transfer by protocol type",
    cases=(
        Case(
            (_MATCH_PROTOCOL,),
            Outcome(effects_palette=EDITOR_ROUTE, effects_palette_combined=EDITOR_ROUTE),
        ),
    ),
    otherwise=Outcome(effects_palette=EARLY_EDITOR_ROUTE, effects_palette_combined=EARLY_EDITOR_ROUTE),
)


def palette_versions(protocol_ids: frozenset[ProtocolId]) -> tuple[When, ...]:
    return (
        When("2.04.00", "2.01.00", hardware_below="2.02.00", protocol_ids=protocol_ids),
        When("2.04.00", "3.00.00", hardware_below="3.04.00", protocol_ids=protocol_ids),
        When("2.04.00", "3.05.00", hardware_below="4.00.00", protocol_ids=protocol_ids),
    )


def advertised_music_replies(protocol_ids: frozenset[ProtocolId]) -> tuple[Case, Case]:
    return (
        Case(palette_versions(protocol_ids), Outcome(status_inline_music=InlineMusic.STANDARD_PALETTE)),
        Case((When(protocol_ids=protocol_ids),), Outcome(status_inline_music=InlineMusic.DEVICE_STYLE)),
    )


def music_confirmation(
    protocol_ids: frozenset[ProtocolId], confirm: Mapping[Capability | EffectKind, Evidence]
) -> Rule:
    readback = Outcome(confirm=confirm)
    return Rule(
        "the device picker accepts a selection by acknowledgement, not a style echo",
        cases=(
            Case(palette_versions(protocol_ids), readback),
            Case((When(protocol_ids=protocol_ids),), Outcome(confirm={**confirm, Capability.MUSIC: ACK})),
        ),
        otherwise=readback,
    )


def music_rules(
    protocol_ids: frozenset[ProtocolId], confirm: Mapping[Capability | EffectKind, Evidence]
) -> tuple[Rule, Rule, Rule]:
    selector = Rule(
        "music selector by product type and firmware",
        cases=(
            Case(
                (When(protocol_ids=protocol_ids),),
                Outcome(commands_writers_music_selector=_STANDARD_WRITERS.music_selector),
            ),
            Case((When("1.03.00"),), Outcome(commands_writers_music_selector=WHOLE_MUSIC)),
        ),
        otherwise=Outcome(commands_writers_music_selector=SINGLE_WHOLE_MUSIC),
    )
    reply = Rule(
        "Dynamic and Soft report colour on advertised and earlier original controllers",
        cases=(
            *advertised_music_replies(protocol_ids),
            Case((When("1.07.00"),), Outcome(status_inline_music=InlineMusic.STYLED_SENSITIVITY)),
            Case((When("1.03.00"),), Outcome(status_inline_music=InlineMusic.STYLED)),
        ),
        otherwise=Outcome(status_inline_music=InlineMusic.SINGLE),
    )
    return selector, reply, music_confirmation(protocol_ids, confirm)


music = music_rules(_PROTOCOL_IDS, COLOUR_CONFIRM)

music_modes = Rule(
    "music modes by product type and versions",
    cases=(
        Case(palette_versions(_PROTOCOL_IDS), Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)),
        Case((_MATCH_PROTOCOL,), Outcome(music_modes=RGB_MUSIC.modes)),
        Case((When("1.07.00"),), Outcome(music_modes=RGB_MUSIC_WITH_PALETTE.modes)),
        Case((When("1.03.00"),), Outcome(music_modes=RGB_MUSIC.modes)),
    ),
    otherwise=Outcome(music_modes=RGB_MUSIC.modes[:1]),
)


_ORIGINAL_SCENES = frozenset({4, 5, 7, 8, 9, 10, 16})


_FULL_CATALOGUE = Outcome(scenes_uploads=True, scenes_selector_codes=frozenset())
_BUILT_IN_ONLY = Outcome(scenes_uploads=False, scenes_selector_codes=_ORIGINAL_SCENES)
_SCENE_FIRMWARE = When("1.03.00")

scene_uploads = Rule(
    "scene uploads by protocol ID and firmware",
    cases=(Case((_MATCH_PROTOCOL, _SCENE_FIRMWARE), _FULL_CATALOGUE),),
    otherwise=_BUILT_IN_ONLY,
)
scene_uploads_from_code_two = Rule(
    "scene catalogue by protocol ID and firmware",
    cases=(
        Case((When(protocol_ids=frozenset({ProtocolId(10, 2)})), _SCENE_FIRMWARE), _FULL_CATALOGUE),
        Case((_MATCH_PROTOCOL,), Outcome(scenes_uploads=False, scenes_selector_codes=_ORIGINAL_SCENES | {0, 1})),
    ),
    otherwise=_BUILT_IN_ONLY,
)
