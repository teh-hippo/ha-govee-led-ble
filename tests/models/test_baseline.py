"""Every registered model sends or refuses what master did, for each lamp identity the baseline recorded.

A record holds the request's arguments, master's final outcome (sent or refused) and its bytes. Each is replayed against
the model with the identity's rules applied: a sent record must produce the same bytes, a refused one must be refused.
An identity the rules cannot resolve yet is not ready: it is tested to be refused, never graded as bytes. Records the
rebuild has no command for are listed in UNGRADED with the reason.

Where a frame is rewritten on its way out, the baseline keeps what goes on the wire. effect.* records compile the
model's Studio template for the lowest DIY destination the baseline used. Video templates are recorded as compiled
settings, not frames; video.* frames are recorded with a video mode brightness of 0, where the integration sends the
lamp's own.
"""

import inspect
import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content, content_route
from custom_components.ha_govee_led_ble.effects.content import (
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
    EffectError,
)
from custom_components.ha_govee_led_ble.models.authoring import music_template, video_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    IdentityValue,
    Model,
    Read,
    Register,
    VideoSetting,
    outcomes,
    required,
    resolve,
)
from custom_components.ha_govee_led_ble.protocol.writers import video_settings
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlankScreen,
    Brightness,
    Colour,
    ColourTemp,
    DreamviewSameBrightness,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    EdgeBrightness,
    Intent,
    MusicIntent,
    PartPower,
    Power,
    Query,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetRegister,
    VideoIntent,
    WhiteBalance,
    frames,
    steps,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests.lamps import SYNTHETIC_MODELS

BASELINE = json.loads((Path(__file__).parents[2] / "tools/rebuild_baseline/baseline.json").read_text())["full"]
VIDEO_TEMPLATES = "effect.video."
# A lamp newer than any rule's cut-off: the identity a model gets where master reads no version or protocol ID.
READY_VERSION = "99.99.99"
# video.* builders were called without the lamp's video brightness, so their frames carry 0.
BUILDER_BRIGHTNESS = 0
VIDEO_SETTINGS = {
    "video.white_balance": VideoSetting.WHITE_BALANCE,
    "video.relative_brightness": VideoSetting.RELATIVE_BRIGHTNESS,
    "video.blank_screen.on": VideoSetting.BLANK_SCREEN,
}
DREAMVIEW_INTENTS: dict[str, Callable[[dict[str, Any]], Intent]] = {
    "switch_group": lambda a: DreamviewSwitch(a["values"]["enabled"]),
    "same_brightness": lambda a: DreamviewSameBrightness(a["values"]["enabled"]),
    "saturation": lambda a: DreamviewSaturation(a["values"]["saturation"]),
    "sound": lambda a: DreamviewSound(a["values"]["enabled"], a["values"]["softness"]),
}
# Records the rebuild has no command for, by name prefix. A model that gains one removes its line and is graded.
UNGRADED = {
    "query.pact": "the rebuild takes the protocol ID from advertisements only",
    "dreamview.query.": "the rebuild's DreamView reads are not mapped",
    "dreamview.member_": "the rebuild numbers DreamView members from the lamp itself, master from its first member",
    "dreamview.video_settings": "the rebuild names DreamView sample areas and contents, master numbers them",
    "dreamview.delete_group": "the rebuild has no DreamView group deletion",
}
# Cases the rebuild's model does not yet reproduce, as (sku, label prefix, name prefix, kind, reason). Remove one when
# fixed: each is strict, so a fixed case fails until its line is gone. The kind is the difference the reason predicts:
# "differs" (other bytes), "refused" (master sent it) or "extra" (master refused or never granted it).
PACT_1_1_NO_SOUND = (
    "master's 1/1 profile has no video sound effects, so master refuses them; the rebuild grants them to 1/1 from "
    "firmware 1.06.01 on hardware 1.x and 1.07.02 on hardware 3.x"
)
PACT_1_1_NO_WHITE_BALANCE = (
    "master's 1/1 profile exposes no video white balance; the rebuild grants it by version on any protocol ID"
)
UNLISTED_DREAMVIEW = (
    "master grants DreamView only on 1/1, 2/1, 3/1 and 4/1; the rebuild treats an unlisted protocol ID like its newest "
    "and keeps DreamView"
)
SEGMENT_PAGE_LIMIT = (
    "master offers four segment pages on 3/1 hardware 3.x, which answers four records per page; the rebuild's query "
    "accepts any page number"
)
CHIP_3_SCENE_FORMAT_1 = (
    "master withheld format-1 scenes below firmware 1.06.00; a real H618A on 3/1 hardware 3.08.01, firmware 1.00.11 "
    "accepted and reported format-1 scenes, so 3/1 hardware 3.x gets format 1"
)
SCENE_FORMAT_AT_HARDWARE_1_00_03 = (
    "master offered scene format 1 from hardware 1.00.02; for this product type the reference needs 1.00.03, and the "
    "rebuild follows it (decided 2026-12-07)"
)
SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS = (
    "master converted format-1 scenes below firmware 1.06.00 or hardware 1.00.02 through an unreachable path; the "
    "live reference screen withholds format 1 there, and the rebuild follows it"
)
SCENE_AS_CATALOGUED = (
    "master fitted a layered scene to the light count and folded its layer options on older lamps; the reference sends "
    "a catalogue scene as the catalogue gives it, at the speed chosen, and the rebuild follows it (decided 2026-12-07)"
)
INITIALISED_LAYERED_BACKGROUND = (
    "H617A's 501 template now follows the reference's initialised blue background and rainbow split, matching H618A; "
    "master emitted the previous uninitialised green seed"
)
SECTIONS_WITH_LEVELS = (
    "master read older section pages colour only, four per page, from an unrouted screen; the live reference screen "
    "reads brightness and colour three per page on every identity, and the rebuild follows it (decided 2026-12-07)"
)
UNLISTED_PROTOCOL = "master narrows an unlisted protocol ID; the rebuild treats it as the newest listed ID"
# Records whose bytes follow the live unified RGBIC reference screen rather than master's unrouted defaults.
_SELECT_MUSIC = "3301010000000000000000000000000000000033"
LIVE_SCREEN_COLOUR_MODE_SELECTOR = (
    "master queried colour mode with selector 0 from an unrouted screen; the live reference screen sends selector 1"
)
_SHINY_REFERENCE = [
    _SELECT_MUSIC,
    "a3000102413107ff0000ff7f00ffff0000ff0057",
    "a3ff0000ff00ffff8b00ff05640a0000000000bc",
    "3305133163000000000000000000000000000077",
]
_DAY_AND_NIGHT_7_20 = [
    _SELECT_MUSIC,
    "a3000102413707ff0000ff7f00ffff0000ff0051",
    "a3ff0000ff00ffff8b00ff0714000000000000c4",
    "3305133763000000000000000000000000000071",
]
_DAY_AND_NIGHT_10_20 = [
    _SELECT_MUSIC,
    "a3000102413707ff0000ff7f00ffff0000ff0051",
    "a3ff0000ff00ffff8b00ff0a14000000000000c9",
    "3305133763000000000000000000000000000071",
]
_SEPARATION_SHORT = [
    _SELECT_MUSIC,
    "a3000102413207ff0000ff7f00ffff0000ff0054",
    "a3ff0000ff00ffff8b00ff0300610000000000b5",
    "3305133263000000000000000000000000000074",
]
_FOUNTAIN_IC1 = [
    _SELECT_MUSIC,
    "a3000102413507ff0000ff7f00ffff0000ff0053",
    "a3ff0000ff00ffff8b00ff010101500000000086",
    "3305133563000000000000000000000000000073",
]
_PIANO_KEYS_30 = [
    _SELECT_MUSIC,
    "a3000102413407ff0000ff7f00ffff0000ff0052",
    "a3ff0000ff00ffff8b00ff000f0a0107000000d4",
    "3305133463000000000000000000000000000072",
]
REFERENCE_FRAMES = {
    ("H612A", "music.day_and_night"): _DAY_AND_NIGHT_10_20,
    ("H612A", "music.fountain"): [
        _SELECT_MUSIC,
        "a3000102413507ff0000ff7f00ffff0000ff0053",
        "a3ff0000ff00ffff8b00ff010105500000000082",
        "3305133563000000000000000000000000000073",
    ],
    ("H612A", "music.hopping"): [
        _SELECT_MUSIC,
        "a3000103413307ff0000ff7f00ffff0000ff0054",
        "a3010000ff00ffff8b00ff010101196201030352",
        "a3ff080000000000000000000000000000000054",
        "3305133363000000000000000000000000000075",
    ],
    ("H612A", "music.separation"): _SEPARATION_SHORT,
    ("H612A", "music.shiny"): _SHINY_REFERENCE,
    ("H612A", "geometry.ic1.music.fountain"): _FOUNTAIN_IC1,
    ("H612A", "geometry.ic1.music.hopping"): [
        _SELECT_MUSIC,
        "a3000103413307ff0000ff7f00ffff0000ff0054",
        "a3010000ff00ffff8b00ff010101196201030150",
        "a3ff01000000000000000000000000000000005d",
        "3305133363000000000000000000000000000075",
    ],
    ("H612A", "geometry.ic1.music.separation"): _SEPARATION_SHORT,
    ("H612A", "geometry.ic1.music.shiny"): _SHINY_REFERENCE,
    ("H617A", "music.separation"): _SEPARATION_SHORT,
    ("H617A", "music.hopping"): [
        _SELECT_MUSIC,
        "a3000103413307ff0000ff7f00ffff0000ff0054",
        "a3010000ff00ffff8b00ff010101196201030253",
        "a3ff06000000000000000000000000000000005a",
        "3305133363000000000000000000000000000075",
    ],
    ("H617A", "music.piano_keys"): [
        _SELECT_MUSIC,
        "a3000102413407ff0000ff7f00ffff0000ff0052",
        "a3ff0000ff00ffff8b00ff000b0a0405000000d7",
        "3305133463000000000000000000000000000072",
    ],
    ("H617A", "music.fountain"): [
        _SELECT_MUSIC,
        "a3000102413507ff0000ff7f00ffff0000ff0053",
        "a3ff0000ff00ffff8b00ff010103500000000084",
        "3305133563000000000000000000000000000073",
    ],
    ("H617A", "music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H617A", "music.shiny"): _SHINY_REFERENCE,
    ("H617C", "music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H617E", "music.hopping"): [
        _SELECT_MUSIC,
        "a3000103413307ff0000ff7f00ffff0000ff0054",
        "a3010000ff00ffff8b00ff010101196201030455",
        "a3ff0c0000000000000000000000000000000050",
        "3305133363000000000000000000000000000075",
    ],
    ("H617E", "music.piano_keys"): _PIANO_KEYS_30,
    ("H617E", "music.separation"): [
        _SELECT_MUSIC,
        "a3000102413207ff0000ff7f00ffff0000ff0054",
        "a3ff0000ff00ffff8b00ff0300630000000000b7",
        "3305133263000000000000000000000000000074",
    ],
    ("H617E", "music.fountain"): [
        _SELECT_MUSIC,
        "a3000102413507ff0000ff7f00ffff0000ff0053",
        "a3ff0000ff00ffff8b00ff010203550000000082",
        "3305133563000000000000000000000000000073",
    ],
    ("H617E", "music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H617E", "music.shiny"): _SHINY_REFERENCE,
    ("H617F", "music.hopping"): [
        _SELECT_MUSIC,
        "a3000103413307ff0000ff7f00ffff0000ff0054",
        "a3010000ff00ffff8b00ff010101196201030657",
        "a3ff12000000000000000000000000000000004e",
        "3305133363000000000000000000000000000075",
    ],
    ("H617F", "music.separation"): [
        _SELECT_MUSIC,
        "a3000102413207ff0000ff7f00ffff0000ff0054",
        "a3ff0000ff00ffff8b00ff0300630000000000b7",
        "3305133263000000000000000000000000000074",
    ],
    ("H617F", "music.fountain"): [
        _SELECT_MUSIC,
        "a3000102413507ff0000ff7f00ffff0000ff0053",
        "a3ff0000ff00ffff8b00ff010205550000000084",
        "3305133563000000000000000000000000000073",
    ],
    ("H617F", "music.shiny"): _SHINY_REFERENCE,
    ("H618A", "music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H619A", "music.day_and_night"): _DAY_AND_NIGHT_10_20,
    ("H61E5", "music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H61E5", "music.piano_keys"): [
        _SELECT_MUSIC,
        "a3000102413407ff0000ff7f00ffff0000ff0052",
        "a3ff0000ff00ffff8b00ff000f230107000000fd",
        "3305133463000000000000000000000000000072",
    ],
    ("H61E5", "geometry.ic30.music.day_and_night"): _DAY_AND_NIGHT_7_20,
    ("H61E5", "geometry.ic30.music.piano_keys"): _PIANO_KEYS_30,
    ("H61E5", "geometry.ic1.music.day_and_night"): [
        _SELECT_MUSIC,
        "a3000102413707ff0000ff7f00ffff0000ff0051",
        "a3ff0000ff00ffff8b00ff0114000000000000c2",
        "3305133763000000000000000000000000000071",
    ],
    ("H61E5", "geometry.ic1.music.fountain"): _FOUNTAIN_IC1,
}
DAY_AND_NIGHT_MIN_PIECE = (
    "master refused day_and_night at one light because lights // 2 produced zero; the rebuild clamps piece_count to at "
    "least one"
)
PRODUCT_TYPE_SETTINGS = (
    "master gave the panel/ring switches and power-on behaviour only to the owner-qualified H60A6; the reference "
    "gives them to the product type whatever the identity, and the rebuild follows it (decided 2026-12-07)"
)
DIY_DESTINATION_FROM_ONE = (
    "master accepted destination 0, while the reference allocates saved DIY effects at destinations 1 through 240"
)
H60A1_STANDARD_MODE_QUERY = (
    "master sent a bulk AC03 status query from another model's path; the live reference screen for H60A1 uses "
    "standalone AA0501 colour-mode reads with no bulk status"
)
H6020_LIVE_KELVIN_RANGE = (
    "master clamped colour temperature to 2200..6500 from an unrouted helper; the live reference screen clamps "
    "product type 210 to 2700..6500"
)
H6020_VERSION_READS = (
    "master omitted firmware and hardware queries from H6020's read domains; the reference reads both on setup and "
    "the rebuild reads them on every connection"
)
PAINT_TEMPLATE_BLACK_BACKGROUND = (
    "master's H6076 paint template hardcoded a white background; the rebuild's generic paint template omits background "
    "and compiles to black while PHYSICAL_IC_PAINT supplies white in Studio"
)
H6076_KELVIN_WITHOUT_PROTOCOL_ID = (
    "master gave 2700..6500 K unless protocol ID was 1/1; the reference gives 2200..6500 K whenever protocol type is "
    "not 2, including when no protocol ID is advertised"
)
KNOWN_FAILURES: tuple[tuple[str, str, str, str, str], ...] = (
    ("H600A", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H601C", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6020", "unidentified", "color_temp.below_min", "differs", H6020_LIVE_KELVIN_RANGE),
    ("H6020", "unidentified", "color_temp.min", "differs", H6020_LIVE_KELVIN_RANGE),
    ("H6020", "unidentified", "query.firmware", "extra", H6020_VERSION_READS),
    ("H6020", "unidentified", "query.hardware", "extra", H6020_VERSION_READS),
    ("H6076", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H6076", "", "effect.single-layer.template:paint", "differs", PAINT_TEMPLATE_BLACK_BACKGROUND),
    ("H6076", "fw1.02.00", "color_temp.below_min", "differs", H6076_KELVIN_WITHOUT_PROTOCOL_ID),
    ("H60A1", "", "query.bulk_status", "refused", H60A1_STANDARD_MODE_QUERY),
    ("H60A1", "", "query.colour_mode", "differs", H60A1_STANDARD_MODE_QUERY),
    ("H60A6", "pact2.1-fw", "boolean.", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "power_on_behaviour.query", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "query.bulk_status", "differs", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "query.colour_mode", "differs", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "rgb.", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H60A6", "pact2.1-fw", "segment.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H6199", "pact1-telink-fw1.6.1", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.07.02-hw3.02.01", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.03.99", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.05.00", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.03.99", "video.white_balance", "extra", PACT_1_1_NO_WHITE_BALANCE),
    ("H6199", "pact1.1-fw1.10.04-hw3.04.00", "video.white_balance", "extra", PACT_1_1_NO_WHITE_BALANCE),
    ("H6199", "pact1.1-fw1.10.04-hw3.05.00", "video.white_balance", "extra", PACT_1_1_NO_WHITE_BALANCE),
    ("H6199", "pact5.1-", "dreamview.", "extra", UNLISTED_DREAMVIEW),
    ("H618A", "pact3-hw3", "query.segments.5", "extra", SEGMENT_PAGE_LIMIT),
    ("H618A", "pact3-hw3", "scene.flying", "extra", CHIP_3_SCENE_FORMAT_1),
    ("H617A", "fw1.6-hw1.0.2", "scene.flying", "refused", SCENE_FORMAT_AT_HARDWARE_1_00_03),
    ("H617A", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H617C", "fw1.06.00-hw1.00.02", "scene.awaken c", "refused", SCENE_FORMAT_AT_HARDWARE_1_00_03),
    ("H617C", "fw1.06.00-hw1.00.02", "scene.green reign", "refused", SCENE_FORMAT_AT_HARDWARE_1_00_03),
    ("H617E", "fw1.06.00-hw1.00.02", "scene.green reign", "refused", SCENE_FORMAT_AT_HARDWARE_1_00_03),
    ("H617E", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H617F", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H619A", "fw1.05.99-hw1.00.02", "scene.awaken c", "refused", SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS),
    ("H619A", "fw1.05.99-hw1.00.02", "scene.green reign", "refused", SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS),
    ("H619A", "fw1.06.00-hw1.00.01", "scene.awaken c", "refused", SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS),
    ("H619A", "fw1.06.00-hw1.00.01", "scene.green reign", "refused", SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS),
    ("H612A", "pact", "geometry.ic1.music.day_and_night", "extra", DAY_AND_NIGHT_MIN_PIECE),
    ("H612A", "pact", "geometry.ic1.scene.awaken c", "differs", SCENE_AS_CATALOGUED),
    ("H612A", "pact", "geometry.ic1.scene.dracarys", "differs", SCENE_AS_CATALOGUED),
    ("H612A", "pact", "geometry.ic1.scene.green reign", "differs", SCENE_AS_CATALOGUED),
    ("H612A", "pact", "geometry.ic1.effect.advanced.template:native-diy:501", "differs", SCENE_AS_CATALOGUED),
    ("H612A", "unidentified", "boolean.gradual.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "effect.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.effect.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.music.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.rgb.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.scene.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "music.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "power_on_behaviour.query", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "query.colour_mode", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "rgb.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "scene.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "segment.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "pact", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H61E5", "pact", "scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic30.scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.forest", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.sports", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.effect.advanced.template:native-diy:501", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "unidentified", "boolean.gradual.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "effect.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.effect.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.music.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.rgb.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.scene.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.effect.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.music.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.rgb.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.scene.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic30.segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "music.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "query.colour_mode", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "rgb.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "scene.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H617A", "", "scene.mother's day", "differs", SCENE_AS_CATALOGUED),
    (
        "H617A",
        "",
        "effect.advanced.template:native-diy:501",
        "differs",
        INITIALISED_LAYERED_BACKGROUND,
    ),
    ("H618A", "", "scene.mother's day", "differs", SCENE_AS_CATALOGUED),
    ("H617E", "fw1.0", "scene.dreamland-b", "differs", SCENE_AS_CATALOGUED),
    ("H618A", "fw1.06.00-hw1.00.01", "query.segments.", "differs", SECTIONS_WITH_LEVELS),
    ("H618A", "legacy", "query.segments.", "differs", SECTIONS_WITH_LEVELS),
    ("H618A", "pact3.1-fw1.05.00-hw2.99.99", "query.segments.", "differs", SECTIONS_WITH_LEVELS),
    ("H618A", "fw1.06.00-hw1.00.01", "query.segments.5", "extra", SECTIONS_WITH_LEVELS),
    ("H618A", "legacy", "query.segments.5", "extra", SECTIONS_WITH_LEVELS),
    ("H618A", "pact3.1-fw1.05.00-hw2.99.99", "query.segments.5", "extra", SECTIONS_WITH_LEVELS),
    ("H619A", "fw1.05.99-hw1.00.02", "query.segments.", "differs", SECTIONS_WITH_LEVELS),
    ("H619A", "fw1.06.00-hw1.00.01", "query.segments.", "differs", SECTIONS_WITH_LEVELS),
    ("H619A", "fw1.05.99-hw1.00.02", "query.segments.4", "extra", SECTIONS_WITH_LEVELS),
    ("H619A", "fw1.06.00-hw1.00.01", "query.segments.4", "extra", SECTIONS_WITH_LEVELS),
    ("H60A6", "fw1.00.41-hw1.04.02", "boolean.panel_enabled.", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.41-hw1.04.02", "boolean.ring_enabled.", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.41-hw1.04.02", "power_on_behaviour.query", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.41-hw1.04.02", "query.bulk_status", "differs", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.41-hw1.04.02", "query.colour_mode", "differs", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.42-hw1.04.03", "boolean.panel_enabled.", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.42-hw1.04.03", "boolean.ring_enabled.", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.42-hw1.04.03", "power_on_behaviour.query", "extra", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.42-hw1.04.03", "query.bulk_status", "differs", PRODUCT_TYPE_SETTINGS),
    ("H60A6", "fw1.00.42-hw1.04.03", "query.colour_mode", "differs", PRODUCT_TYPE_SETTINGS),
)


@cache
def _templates(sku: str, lights: int | None = None) -> dict[str, Any]:
    templates: dict[str, Any] = {}
    candidates = [
        resolve(replace(m, rules=()), None, None, lights=lights)
        if lights is not None and m.installed is not None
        else m
        for m in outcomes(MODELS[sku])
    ]
    for resolved in candidates:
        authored = dict(projection.templates(resolved))
        if resolved.paint is not None:
            capacity = resolved.lights if resolved.paint.addressing == "lights" else resolved.commands.segments
            if capacity:
                authored["template:paint"] = {
                    "kind": PAINTED_KIND,
                    "effect": resolved.paint.default_style,
                    "speed": resolved.paint.default_speed,
                    "brightness": resolved.paint.default_brightness,
                    "segments": [None] * capacity,
                }
        if resolved.palette is not None:
            for family in resolved.palette.families:
                for style in family.substyles:
                    content = {
                        "kind": PALETTE_KIND,
                        "family": family.code,
                        "variant": style.code,
                        "speed": 50,
                        "palette": [list(colour) for colour in resolved.palette.default_colours[: family.palette_max]],
                    }
                    authored[f"template:single:{family.code}:{style.code}"] = content
                    if family.supports_multi:
                        authored[f"template:multi:{family.code}:{style.code}"] = {
                            **content,
                            "kind": PALETTE_COMBINED_KIND,
                            "effects": [{"family": family.code, "variant": style.code}],
                        }
        if resolved.music is not None:
            authored.update(
                {f"template:music:{mode.slug}": music_template(resolved, mode.slug) for mode in resolved.music.modes}
            )
        if resolved.video is not None:
            authored.update(
                {f"template:video:{mode.slug}": video_template(resolved, mode.slug) for mode in resolved.video.modes}
            )
        for template_id, content in authored.items():
            current = templates.get(template_id)
            score = (content.get("sensitivity", 0), sum(value is not None for value in content.values()))
            current_score = (
                (-1, -1)
                if current is None
                else (current.get("sensitivity", 0), sum(value is not None for value in current.values()))
            )
            if score > current_score:
                templates[template_id] = content
    return templates


def _ungraded(name: str) -> str | None:
    return next((reason for prefix, reason in UNGRADED.items() if name.startswith(prefix)), None)


def _geometry_target(model: Model, name: str, args: dict[str, Any]) -> tuple[Model, str]:
    """Resolve `geometry.ic<N>.<inner>` records against the model's installed light count."""
    if name.startswith("geometry.ic") and "ic_count" in args.get("geometry", {}):
        if model.installed is None:
            raise ValueError(f"{model.sku} has no installed geometry")
        _, _, rest = name.partition(".")
        _, _, inner = rest.partition(".")
        return resolve(replace(model, rules=()), None, None, lights=args["geometry"]["ic_count"]), inner
    return model, name


def _records(sku: str, label: str) -> dict[str, dict[str, Any]]:
    """Every record of an identity: the declared ones, replaced by the identity's changes, without its removals."""
    entry = BASELINE[sku]["revisions"][label]
    records = {**BASELINE[sku]["declared"], **entry["changed"]}
    for name in entry["removed"]:
        records.pop(name, None)
    return records


def _union(sku: str) -> dict[str, dict[str, Any]]:
    """A representative record of every request any identity of the SKU, or its declaration, made."""
    union = dict(BASELINE[sku]["declared"])
    for entry in BASELINE[sku]["revisions"].values():
        for name, record in entry["changed"].items():
            union.setdefault(name, record)
    return union


def _absent(sku: str, label: str) -> dict[str, dict[str, Any]]:
    """Requests master never granted this identity, whether or not the declaration did."""
    granted = _records(sku, label)
    return {
        name: record
        for name, record in _union(sku).items()
        if name not in granted and record["outcome"] != "master_fault"
    }


def _inputs(sku: str, label: str) -> dict[str, Any]:
    """The identity as the rules' inputs: whatever master was given, with no invented value."""
    context = BASELINE[sku]["revisions"][label]["context"]
    protocol_type, protocol_code = context["pact"]
    wifi_firmware, wifi_hardware = context.get("wifi", (None, None))
    inputs: dict[str, Any] = {
        "firmware": context["firmware"],
        "hardware": context["hardware"],
        "protocol_id": None if protocol_type is protocol_code is None else (protocol_type, protocol_code),
        "wifi_firmware": wifi_firmware,
        "wifi_hardware": wifi_hardware,
    }
    qualification = {
        "original_controller": context.get("original_controller"),  # "name", "versions" or absent
        "plaintext_marker": context.get("plaintext_marker"),
        "configured": context.get("configured"),  # which of firmware and hardware were entered by hand
    }
    return inputs | {key: value for key, value in qualification.items() if value is not None}


def _missing_required(sku: str, label: str) -> list[IdentityValue]:
    """The values setup waits for that the identity lacks (protocol ID and light count come from the record itself)."""
    inputs = _inputs(sku, label)
    needs = required(MODELS[sku]) - {IdentityValue.PROTOCOL_ID, IdentityValue.PHYSICAL_IC_COUNT}
    return [value for value in sorted(needs) if inputs[value.value] is None]


def _missing_inputs(sku: str, label: str) -> list[str]:
    taken = inspect.signature(resolve).parameters
    return sorted(key for key in _inputs(sku, label) if key not in taken)


def _records_versions(sku: str) -> bool:
    return any(
        entry["context"]["firmware"] is not None or entry["context"]["hardware"] is not None
        for entry in BASELINE[sku]["revisions"].values()
    )


def _records_version(sku: str, field: str) -> bool:
    return any(entry["context"][field] is not None for entry in BASELINE[sku]["revisions"].values())


@cache
def _resolved(sku: str, label: str) -> Model | None:
    """The model with the identity's rules applied; None where a rule needs a value the identity lacks, or an input
    the rebuild cannot take yet (which fails test_the_rebuild_takes_every_recorded_input)."""
    if _missing_inputs(sku, label):
        return None
    inputs = _inputs(sku, label)
    missing = _missing_required(sku, label)
    if not missing:
        return resolve(MODELS[sku], **inputs)
    if not MODELS[sku].rules and not _records_versions(sku):
        return resolve(MODELS[sku], **inputs | {"firmware": READY_VERSION, "hardware": READY_VERSION})
    used = frozenset().union(*(rule.uses() for rule in MODELS[sku].rules))
    unneeded = {
        value.value: READY_VERSION for value in missing if value not in used and not _records_version(sku, value.value)
    }
    if len(unneeded) == len(missing):
        return resolve(MODELS[sku], **inputs | unneeded)
    if not BASELINE[sku]["identity_independent"]:
        return None
    protocol_ids = MODELS[sku].protocol_ids
    ready = inputs | {"firmware": READY_VERSION, "hardware": READY_VERSION}
    return resolve(MODELS[sku], **ready | {"protocol_id": max(protocol_ids, default=None)})


def intent(model: Model, name: str, args: dict[str, Any]) -> Intent:
    """The request a record was made with, rebuilt from its arguments against the resolved model."""
    family, _, rest = name.partition(".")
    kind = rest.split(".")[0]
    match family, kind:
        case "boolean", "gradual":
            register = Register.GRADUAL
            return Query(register.read) if rest.endswith(".query") else SetRegister(register, int(args["on"]))
        case "boolean", _:
            if rest.endswith(".query"):
                return Query(Read.PARTS)
            return PartPower(args["control"].removesuffix("_enabled"), args["on"])
        case "power_on_behaviour", "query":
            return Query(Read.POWER_ON_BEHAVIOUR)
        case "power", _:
            return Power(args["on"])
        case "brightness", _:
            return Brightness(args["percent"])
        case "rgb", _:
            return Colour(tuple(args["rgb"]))
        case "color_temp", _:
            return ColourTemp(args["kelvin"])
        case "segment", "color":
            return SegmentColour(tuple((tuple(segments), tuple(rgb)) for segments, rgb in args["groups"]))
        case "segment", "brightness":
            return SegmentBrightness(tuple(args["segments"]), args["percent"])
        case "segment", "color_temp":
            return SegmentColourTemp(tuple(args["segments"]), args["kelvin"])
        case "query", _:
            return Query(Read(args["read"]), args.get("group", 0))
        case "scene", _:
            return Scene(args["key"])
        case "music", _:
            return MusicIntent(args["mode"], args["sensitivity"])
        case "dreamview", _:
            return DREAMVIEW_INTENTS[args["setting"]](args)
        case "effect", _:
            lights = model.lights if model.installed is not None and model.lights != MODELS[model.sku].lights else None
            template = _templates(model.sku.upper(), lights).get(args["template"])
            if template is None:
                raise ValueError(f"{model.sku} has no template {args['template']}")
            try:
                compiled = compile_content(model, template, diy_code=args["slot"])
            except EffectError:  # a fixed-route effect refuses the recorded fallback destination; master took none
                route = content_route(model, template)
                if route is None or route.fixed_code is None:
                    raise
                compiled = compile_content(model, template)
            intent_ = compiled.intent
            return replace(intent_, brightness=BUILDER_BRIGHTNESS) if isinstance(intent_, VideoIntent) else intent_
        case "video", "mode":
            return VideoIntent(
                args["mode"],
                whole_screen=args["whole_screen"],
                saturation=args["saturation"],
                sound_effects=args["sound_effects"],
                softness=args["softness"],
                brightness=BUILDER_BRIGHTNESS,
            )
        case "video", "relative_brightness":
            return EdgeBrightness(tuple(args["levels"]))
        case "video", "blank_screen":
            return BlankScreen(args["on"])
        case "video", "white_balance":
            return WhiteBalance(1)
    raise AssertionError(f"unmapped baseline record {name}")


def _frames(model: Model, sent: Intent) -> list[bytes]:
    return [frame for step in steps(model, sent, lambda _key: None) for frame in frames(model, step)]


def _ready_identities() -> list[tuple[str, str]]:
    return [
        (sku, label)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _resolved(sku, label) is not None
    ]


def _known_failures(sku: str, label: str, names: Iterable[str]) -> dict[str, str]:
    """The kind of difference each known failure predicts, by record name."""
    return {
        name: kind
        for name in names
        for known_sku, label_prefix, name_prefix, kind, _reason in KNOWN_FAILURES
        if known_sku == sku and label.startswith(label_prefix) and name.startswith(name_prefix)
    }


def _kind(problem: str) -> str:
    if problem.startswith("refused"):
        return "refused"
    return "differs" if problem.startswith("sent [") else "extra"


def _graded(record: dict[str, Any], name: str) -> bool:
    return _ungraded(name) is None and record["outcome"] != "master_fault"


def _mismatches(model: Model, sku: str, label: str) -> dict[str, str]:
    """Every record the rebuild gets wrong for this identity, and every request it grants that master never did."""
    found: dict[str, str] = {}
    for name, record in _records(sku, label).items():
        if not _graded(record, name):
            continue
        try:
            sent = _graded_frames(model, name, record)
        except ValueError as exc:
            if record["outcome"] != "refused":
                found[name] = f"refused ({exc}); master sent it"
            continue
        except AssertionError as exc:
            found[name] = f"compiled settings differ: {exc}"
            continue
        if record["outcome"] == "refused":
            found[name] = "sent; master refused it"
            continue
        expected = [] if "settings" in record else record.get("wire", record["frames"])
        expected = REFERENCE_FRAMES.get((sku, name), expected)
        if sent != expected:
            found[name] = f"sent {sent}; master sent {expected}"
    for name, record in _absent(sku, label).items():
        if _ungraded(name) is not None or name.startswith(VIDEO_TEMPLATES):
            continue
        try:
            target, inner = _geometry_target(model, name, record["args"])
        except ValueError:
            continue
        if inner in VIDEO_SETTINGS:
            if VIDEO_SETTINGS[inner] in target.video_settings:
                found[name] = "granted; master never granted it to this identity"
            continue
        try:
            _frames(target, intent(target, inner, record["args"]))
        except ValueError:
            continue
        found[name] = "sent; master never granted it to this identity"
    return found


@pytest.mark.parametrize(("sku", "label"), _ready_identities())
def test_matches_baseline(sku: str, label: str) -> None:
    """Every graded record for one identity, reported together; a known failure that passes is reported too."""
    model = _resolved(sku, label)
    assert model is not None
    found = _mismatches(model, sku, label)
    checked = {name for name, record in _records(sku, label).items() if _graded(record, name)} | {
        name for name in _absent(sku, label) if _ungraded(name) is None and not name.startswith(VIDEO_TEMPLATES)
    }
    known = _known_failures(sku, label, checked)
    unexpected = {name: problem for name, problem in sorted(found.items()) if name not in known}
    fixed = sorted(name for name in known if name not in found)
    wrong_kind = {name: found[name] for name, kind in known.items() if name in found and _kind(found[name]) != kind}
    assert not unexpected, "\n".join(f"{name}: {problem}" for name, problem in unexpected.items())
    assert not fixed, f"known failures that now pass, remove them from KNOWN_FAILURES: {fixed}"
    assert not wrong_kind, f"known failures that differ in another way than their reason says: {wrong_kind}"


def _graded_frames(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    model, name = _geometry_target(model, name, record["args"])
    if name in VIDEO_SETTINGS:
        return _video_setting_frames(model, name, record)
    if name.startswith(VIDEO_TEMPLATES):
        return _video_template(model, name, record)
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def _video_setting_frames(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    """A video setting is sent only where the identity's rules grant it, in the bytes master's builder made."""
    setting = VIDEO_SETTINGS[name]
    if setting not in model.video_settings:
        raise ValueError(f"{model.sku} does not grant {setting}")
    if name == "video.white_balance":  # master's builder takes raw gains; the rebuild's intents take a position
        return [video_settings.white_balance(*record["args"]["gains"]).hex()]
    return [frame.hex() for frame in _frames(model, intent(model, name, record["args"]))]


def _video_template(model: Model, name: str, record: dict[str, Any]) -> list[str]:
    """Compiled settings, not bytes: the template's mode and settings must be the baseline's."""
    profile = intent(model, name, record["args"])
    if record["outcome"] == "refused":
        return [frame.hex() for frame in _frames(model, profile)]
    assert isinstance(profile, VideoIntent) and model.video is not None
    payload = record["settings"]
    given = {type(setting): setting for setting in profile.settings}
    white_balance, edges, blank = given[WhiteBalance], given[EdgeBrightness], given[BlankScreen]
    assert isinstance(white_balance, WhiteBalance) and isinstance(edges, EdgeBrightness)
    assert isinstance(blank, BlankScreen)
    assert (profile.mode, white_balance.position, blank.enabled) == (
        payload["mode"],
        payload["white_balance_position"],
        payload["blank_screen"],
    )
    assert (profile.whole_screen, profile.saturation, profile.sound_effects, profile.softness) == (
        payload["full_screen"],
        payload["saturation"],
        payload["sound_effects"],
        payload["sound_effects_softness"],
    )
    assert model.video.white_balance[white_balance.position - 1] == tuple(payload["white_balance_wire"])
    assert edges.levels == tuple(payload["relative_brightness"])
    return []


# Identities the rules cannot resolve on purpose: master decides them without a value the rebuild waits for.
NOT_READY_PINNED = {
    ("H6076", "pact1.1"): "its music rule reads firmware, which this recorded identity does not supply",
    ("H6076", "pact2.1"): "its music rule reads firmware, which this recorded identity does not supply",
    ("H6076", "unidentified"): "its music rule reads firmware, which an unidentified lamp has not reported",
    ("H60A1", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A1", "pact1.2"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A1", "pact2.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A1", "unidentified"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.2"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.3"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.4"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact2.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "unidentified"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H617A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617C", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617E", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617F", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H618A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H6199", "no-pact"): "setup waits for its firmware and hardware, neither of them reported",
    ("H619A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
}
NOT_READY = sorted(
    (sku, label)
    for sku in sorted(MODELS.keys() & BASELINE.keys())
    for label in BASELINE[sku]["revisions"]
    if _resolved(sku, label) is None and not _missing_inputs(sku, label)
)


def test_the_rebuild_takes_every_recorded_input() -> None:
    missing = {
        f"{sku} {label}": _missing_inputs(sku, label)
        for sku in sorted(MODELS.keys() & BASELINE.keys())
        for label in BASELINE[sku]["revisions"]
        if _missing_inputs(sku, label)
    }
    assert not missing, f"resolve lacks these inputs; add them, never drop them: {missing}"


def _byte_cases(sku: str, label: str) -> list[str]:
    return [name for name, record in _records(sku, label).items() if _graded(record, name) and "frames" in record]


def test_every_recorded_identity_and_model_contributes_ready_byte_cases() -> None:
    assert sorted(NOT_READY_PINNED) == NOT_READY
    assert all(_missing_required(sku, label) for sku, label in NOT_READY_PINNED)
    ready = _ready_identities()
    assert all(_byte_cases(sku, label) for sku, label in ready)
    assert {sku for sku, label in ready if _byte_cases(sku, label)} == set(MODELS) & set(BASELINE)


def test_every_record_is_graded_or_listed_as_ungraded() -> None:
    names = {name for sku in MODELS.keys() & BASELINE.keys() for name in BASELINE[sku]["declared"]}
    unmapped = []
    for name in sorted(names):
        if _ungraded(name) is None:
            sku = next(sku for sku in MODELS if name in BASELINE[sku]["declared"])
            record = BASELINE[sku]["declared"][name]
            for candidate in outcomes(MODELS[sku]):
                try:
                    target, inner = _geometry_target(candidate, name, record["args"])
                    if inner not in VIDEO_SETTINGS and not inner.startswith(VIDEO_TEMPLATES):
                        intent(target, inner, record["args"])
                    break
                except ValueError:
                    continue
                except EffectError:
                    if not any(
                        failed_sku == sku
                        and name.startswith(name_prefix)
                        and kind == "refused"
                        and label.startswith(label_prefix)
                        for failed_sku, label_prefix, name_prefix, kind, _reason in KNOWN_FAILURES
                        for label in BASELINE[sku]["revisions"]
                    ):
                        raise
                    break
                except AssertionError:
                    unmapped.append(name)
                    break
    assert not unmapped, f"records neither graded nor listed in UNGRADED: {unmapped}"


def test_every_ungraded_prefix_is_used_by_a_migrated_model() -> None:
    names = {name for sku in MODELS.keys() & BASELINE.keys() for name in _union(sku)}
    unused = [prefix for prefix in UNGRADED if not any(name.startswith(prefix) for name in names)]
    assert not unused, f"UNGRADED prefixes matching no migrated model: {unused}"


def test_every_model_has_a_baseline() -> None:
    missing = set(MODELS) - set(BASELINE) - set(SYNTHETIC_MODELS)
    assert not missing, f"no full baseline for {sorted(missing)}: capture it first (tools/rebuild_baseline)"
