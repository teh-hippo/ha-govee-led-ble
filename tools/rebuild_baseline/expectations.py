"""Reviewed differences, ungraded records and unresolved identities in the rebuild baseline."""

# Records the rebuild has no command for, by name prefix. A model that gains one removes its line and is graded.
UNGRADED = {
    "query.pact": "the rebuild takes the protocol ID from advertisements only",
    "dreamview.query.": "the rebuild's DreamView reads are not mapped",
    "dreamview.member_": "the rebuild numbers DreamView members from the lamp itself, master from its first member",
    "dreamview.video_settings": "the rebuild names DreamView sample areas and contents, master numbers them",
    "dreamview.delete_group": "the rebuild has no DreamView group deletion",
}
# A leading "=" on a label or name requires an exact match instead of a prefix match.
# Cases the rebuild's model does not yet reproduce, as (sku, label prefix, name prefix, kind, reason). Remove one when
# fixed: each is strict, so a fixed case fails until its line is gone. The kind is the difference the reason predicts:
# "differs" (other bytes), "refused" (master sent it) or "extra" (master refused or never granted it).
PACT_1_1_NO_SOUND = (
    "master's 1/1 profile has no video sound effects, so master refuses them; the rebuild grants them to 1/1 from "
    "firmware 1.06.01 on hardware 1.x and 1.07.02 on hardware 3.x"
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
SECTIONS_WITH_LEVELS = (
    "master read older section pages colour only, four per page, from an unrouted screen; the live reference screen "
    "reads brightness and colour three per page on every identity, and the rebuild follows it (decided 2026-12-07)"
)
NORMAL_TEMPLATES = (
    "Master offered generic template 501. The reference editor offers variants 20..32; 501 is a scene selector, "
    "not a template ID."
)
H1A43_SECTIONS = (
    "Master always addressed fifteen sections.  The reference limits the section mask to the installed IC count "
    "below fifteen, so a single IC takes mask 01 00 and cannot address section two."
)
CATALOGUE_SCENE_SPEED = (
    "Master sent the raw scene body.  The reference applies the catalogue default speed to Fire and Forest."
)
H61F5_SECTIONS = (
    "The reference rounds installed ICs up in groups of five.  Master capped 101 ICs at 20 instead of 21 segments."
)
UNLISTED_PROTOCOL = "master narrows an unlisted protocol ID; the rebuild treats it as the newest listed ID"
H6046_NO_PROTOCOL = (
    "master withholds these actions without an advertised protocol ID; the rebuild retains the reference's "
    "product-type controls when no protocol ID is advertised"
)
H6046_MODE_QUERY = "The H6046 connection status read requests colour mode with selector 1, not the historical 0."
H6046_BAR_KELVIN = (
    "master writes only the selected section; the reference expands a colour-temperature selection to every section "
    "of each selected bar"
)
H70C2_SECTIONS = (
    "master used 15 segments and five 3-record pages; the reachable H70C2 screen has 10 sections read four per page "
    "(4+4+2), which the rebuild follows"
)
H70C2_MUSIC = (
    "master's H70C2 records use older defaults for the remaining companion modes; the reachable RGBIC screen scales "
    "Piano Keys and Day and Night to the 200 physical lights"
)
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
_PIANO_KEYS_200 = [
    _SELECT_MUSIC,
    "a3000102413407ff0000ff7f00ffff0000ff0052",
    "a3ff0000ff00ffff8b00ff003c23011e000000d7",
    "3305133463000000000000000000000000000072",
]
_DAY_AND_NIGHT_28_20 = [
    _SELECT_MUSIC,
    "a3000102413707ff0000ff7f00ffff0000ff0051",
    "a3ff0000ff00ffff8b00ff1c14000000000000df",
    "3305133763000000000000000000000000000071",
]
REFERENCE_FRAMES = {
    # The detail controller requests the current mode with selector 1.
    ("H6199", "query.colour_mode"): ["aa050100000000000000000000000000000000ae"],
    # The main button is the lamp's own power; the projection has its own switch.
    ("H6093", "power.on"): ["3301010000000000000000000000000000000033"],
    ("H6093", "power.off"): ["3301000000000000000000000000000000000032"],
    ("H6093", "query.power"): ["aa010000000000000000000000000000000000ab"],
    # Enabling sound starts the first offered track; disabling only changes the setting.
    ("H6093", "boolean.local_sound_enabled.on"): [
        "3330060100000000000000000000000000000004",
        "3331010100000000000000000000000000000002",
    ],
    # Piano Keys mode 7: 20 ICs give ceil(20 * 3 / 4) keys, speed 10 and an off range of 5..7.
    ("H1A43", "music.piano_keys"): [
        _SELECT_MUSIC,
        "a3000102410707ff0000ff7f00ffff0000ff0061",
        "a3ff0000ff00ffff8b00ff000f0a0507000000d0",
        "3305130763000000000000000000000000000041",
    ],
    # The editor serialises the template directly, without the workshop's area expansion or selection fitting.
    **{
        ("H1AB2", f"geometry.ic{count}.effect.advanced.template:layered:shine"): [
            "a300010502022900020a050201ff0003c80101b4",
            "a30101000106ff0000ff7f00ffff0000ff000024",
            "a302ffff0000ff0000800000ef001a000000012a",
            "a3030001333300001414000014010000ff00004b",
            "a3ff80000080000000000000000000000000005c",
            "330504d2070000000000000000000000000000e7",
        ]
        for count in (1, 9)
    },
    ("H1AB2", "music.day_and_night"): [
        _SELECT_MUSIC,
        "a3000102413707ff0000ff7f00ffff0000ff0051",
        "a3ff0000ff00ffff8b00ff0714000000000000c4",
        "3305133763000000000000000000000000000071",
    ],
    ("H1AB2", "geometry.ic1.music.day_and_night"): [
        _SELECT_MUSIC,
        "a3000102413707ff0000ff7f00ffff0000ff0051",
        "a3ff0000ff00ffff8b00ff010a000000000000dc",
        "3305133763000000000000000000000000000071",
    ],
    ("H1AB2", "geometry.ic9.music.day_and_night"): [
        _SELECT_MUSIC,
        "a3000102413707ff0000ff7f00ffff0000ff0051",
        "a3ff0000ff00ffff8b00ff040a000000000000d9",
        "3305133763000000000000000000000000000071",
    ],
    ("H1AB2", "geometry.ic21.music.day_and_night"): [
        _SELECT_MUSIC,
        "a3000102413707ff0000ff7f00ffff0000ff0051",
        "a3ff0000ff00ffff8b00ff0a0a000000000000d7",
        "3305133763000000000000000000000000000071",
    ],
    # The scale editor fixes red and green at 100. The historical probe injected arbitrary gains (37, 86).
    ("H6072", "low_blue_light.set"): ["33ba01016464140000000000000000000000009d"],
    # Rhythm and Bloom start soft: style 1, and speed 20 while there is sound.
    **{
        ("H66A0", f"{prefix}music.{mode}"): sent
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for mode, sent in {
            "rhythm": [_SELECT_MUSIC, "3305130363010000000000000000000000000044"],
            "bloom": [
                _SELECT_MUSIC,
                "a3000102413007ff0000ff7f00ffff0000ff0056",
                "a3ff0000ff00ffff8b00ff0a14000000000000c9",
                "3305133063000000000000000000000000000076",
            ],
        }.items()
    },
    ("H607C", "music.splash"): [
        _SELECT_MUSIC,
        "a3000102418407ff6464ff7d0affff0a1eff1ee0",
        "a3ff0affff050affc814ff000000000000000085",
        "33051384630000000000000000000000000000c2",
    ],
    ("H607C", "music.stippling"): [
        _SELECT_MUSIC,
        "a3000102418307ff6464ff7d0affff0a1eff1ee7",
        "a3ff0affff050affc814ff000000000000000085",
        "33051383630000000000000000000000000000c5",
    ],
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
    ("H70C2", "music.piano_keys"): _PIANO_KEYS_200,
    ("H70C2", "music.day_and_night"): _DAY_AND_NIGHT_28_20,
}
DAY_AND_NIGHT_MIN_PIECE = (
    "master refused day_and_night at one light because lights // 2 produced zero; the rebuild clamps piece_count to at "
    "least one"
)
PRODUCT_TYPE_SETTINGS = (
    "master gave the panel/ring switches and power-on behaviour only to the owner-qualified H60A6; the reference "
    "gives them to the product type whatever the identity, and the rebuild follows it (decided 2026-12-07)"
)
H6097_NO_PROTOCOL = (
    "Master withheld this operation without an advertised protocol ID; the reference selects the type 273 "
    "controller by product type, not protocol values."
)
RETAINED_EDGE_PAIR = "The recorded input lacks the current pair the reference retains after the four edge levels."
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
H6076_KELVIN_WITHOUT_PROTOCOL_ID = (
    "master gave 2700..6500 K unless protocol ID was 1/1; the reference gives 2200..6500 K whenever protocol type is "
    "not 2, including when no protocol ID is advertised"
)
H6076_COMBINED_STATUS = (
    "master used standalone status queries on protocol 2/1; the reachable reference screen requests domains A5 and A3 "
    "together. Base records are parsed only if present, and hardware responses remain unverified"
)
BULB_STOCK_GEOMETRY = (
    "The reference uploads catalogue layers without fitting them to the configured strings. "
    "Master refuses an unqualified count and refits layers at the qualified count."
)
H7020_SAVED_SPIN = "The reference starts saved Spin through scene 508; master starts it through the DIY slot."
H6179_LOCAL_SCENES = (
    "The reference's reachable local scene list contains only codes 4, 5, 7, 8, 9, 10 and 16; "
    "master's sampled catalogue scenes are not in that list."
)
H6053_PAIRED_STATUS = (
    "master queried a segment page below the positive firmware 1.00.12 and hardware 1.00.00 threshold; "
    "the reference reads both paired colours from colour mode there, without segment pages"
)
H6053_BAR_KELVIN = (
    "master addressed only the first section; the reference expands any selected section's Kelvin write to "
    "all six sections of its bar, and the rebuild follows it"
)
H6053_PALETTE_DESTINATION = (
    "master's normal palette template starts destination 254; the reference allocates normal DIY destinations "
    "1 through 240, and FE is an upload prefix rather than an activation destination"
)
H6053_BRIGHTNESS_WITHOUT_PROTOCOL_ID = (
    "master refused brightness without a protocol ID; the reference selects percent brightness unless the ID is "
    "1/1, and the rebuild's identity policy accepts an advertisement without an ID"
)
H6053_MUSIC_WITHOUT_PROTOCOL_ID = (
    "master withheld music without a protocol ID; the reference's music constructor selects the eight modern-coded "
    "modes when no registered ID matches, and the rebuild's identity policy accepts an advertisement without an ID"
)
H6053_SCENES_WITHOUT_PROTOCOL_ID = (
    "master withheld these uploaded scenes without a protocol ID; the reference grants scene formats by firmware "
    "1.01.00 independently of the ID, and the rebuild's identity policy accepts an advertisement without an ID"
)
_H6053_NO_ID = ("fw1.00.10-hw0.00.00", "fw1.00.12-hw1.00.00", "fw1.01.00-hw0.00.00")
H6102_CONFIGURED_EARLY = ("configured-firmware-hardware-pact1.", "configured-firmware-pact1.")
H6102_CONFIGURED_LATER = (
    "configured-firmware-hardware-pact10.",
    "configured-firmware-pact10.",
    "configured-hardware-pact10.",
)
H6102_CONFIGURED = (*H6102_CONFIGURED_EARLY, *H6102_CONFIGURED_LATER)
H6102_UNLISTED = ("pact1.1-fw2.", "pact10.3-")
H6102_LATER = ("pact10.1-", "pact10.2-")
H6102_LEGACY = ("pact1.1-fw1.01.20", "pact1.1-fw1.03.00", "pact1.2-fw1.03.00")
H6102_SECTIONED = ("pact1.1-fw1.03.01", "pact1.1-fw1.03.99", "pact1.1-fw1.04.", "pact1.1-fw1.05.")
H6102_EXTENDED = ("pact1.1-fw1.06.00-hw1.00.03", "pact1.1-fw1.06.99", "pact1.1-fw1.07.00-hw1.00.03")
H6102_MASKED = ("pact1.1-fw1.06.00-hw1.00.02", "pact1.1-fw1.07.00-hw1.00.00")
H6102_RGB_MUSIC = (
    "effect.music.template:music:energetic",
    "music.energetic",
    "music.rhythm",
    "music.rolling",
    "music.spectrum",
    "rgb.",
)
H6102_SCENES = ("scene.awaken c", "scene.dracarys", "scene.green reign", "scene.halloween-a")
CATALOGUE_FORMAT_ONE = "master allowed uploads; catalogue format 1 requires firmware 1.06.00 and hardware 1.00.03"
H6102_REFERENCE_DIFFERENCES = (
    (
        (
            *H6102_SECTIONED[2:],
            *H6102_MASKED,
            *(f"pact10.{code}-fw2.04.00-hw1.00.0{board}" for code in (1, 2) for board in (1, 2)),
        ),
        ("scene.awaken c", "scene.green reign"),
        "refused",
        CATALOGUE_FORMAT_ONE,
    ),
    (
        (*H6102_CONFIGURED, *H6102_LATER, *H6102_SECTIONED[2:], *H6102_EXTENDED, *H6102_MASKED, "pact1.2-fw1.03.01"),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        NORMAL_TEMPLATES,
    ),
    (
        (*H6102_LEGACY, *H6102_SECTIONED, *H6102_EXTENDED, *H6102_MASKED, *H6102_LATER, *H6102_CONFIGURED),
        ("effect.single-layer.template:single:0:0",),
        "refused",
        "master supplied slot zero; the normal editor allocates DIY destinations 1 through 240",
    ),
    (
        ("pact1.2-fw1.03.00",),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        "master offered preset 501 on code 2 before the remap; the original editor has only palette effects",
    ),
    (
        (*H6102_CONFIGURED, *H6102_EXTENDED, *H6102_LATER),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        (*H6102_SECTIONED, *H6102_EXTENDED, *H6102_MASKED, *H6102_CONFIGURED_EARLY, *H6102_UNLISTED),
        (
            "boolean.gradual.",
            "query.segments.1",
            "query.segments.2",
            "query.segments.3",
            "query.segments.4",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        ),
        "extra",
        "master withheld section controls; the remapped controller reads fifteen sections and the blending register",
    ),
    (
        (
            *H6102_LEGACY,
            *H6102_SECTIONED,
            *H6102_EXTENDED,
            H6102_MASKED[0],
            *H6102_UNLISTED,
            *H6102_CONFIGURED_EARLY,
            "configured-firmware-hardware-pact10.",
            "configured-hardware-pact10.",
        ),
        ("boolean.limit.",),
        "extra",
        "both controllers offer current limiting from effective hardware 1.00.02 regardless of version source",
    ),
    (
        (*H6102_CONFIGURED_EARLY, *H6102_EXTENDED, *H6102_UNLISTED),
        ("query.segments.5", "segment.brightness."),
        "extra",
        "firmware 1.06.00 and hardware 1.00.03 enable brightness and three records per page even on the early protocol",
    ),
    (
        (*H6102_CONFIGURED_LATER, *H6102_UNLISTED),
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "extra",
        "the BLE controller grants companion music by version, not by the source of the reported versions",
    ),
    (
        ("pact1.1-fw1.01.19", *H6102_UNLISTED),
        ("query.colour_mode", *H6102_RGB_MUSIC, "scene.sunrise"),
        "extra",
        "master fell back to brightness only; both screens read mode and offer RGB, music and local scenes",
    ),
    (
        ("pact1.1-fw1.01.19", *H6102_LEGACY, *H6102_SECTIONED, *H6102_MASKED, *H6102_UNLISTED),
        ("color_temp.",),
        "extra",
        "temperature is available before the section-brightness gate via the flagged or masked colour controller",
    ),
    (
        H6102_LEGACY,
        H6102_RGB_MUSIC,
        "differs",
        "before firmware 1.03.01 the original screen sends colour 02 and music 01 with a retained byte, not 0B and 11",
    ),
    (
        H6102_UNLISTED,
        H6102_SCENES,
        "extra",
        "master withheld the remapped screen for unlisted combinations; it selects scene uploads and paint by version",
    ),
    (
        ("pact1.2-fw1.03.00",),
        H6102_SCENES,
        "refused",
        "protocol code 2 enables uploaded scenes only after the remap at 1.03.01",
    ),
)
H6117_OLD_SCREEN = (
    "master selected an RGBIC controller by protocol ID alone; the reference selects the old RGB screen below "
    "hardware 1.00.02, with music selector 01 and codes 0/3/1/2"
)
H6117_EARLY_MUSIC = (
    "master reversed Spectrum and Rolling on the early RGBIC controller; the reference assigns them codes 18 and 19"
)
H6117_KELVIN = (
    "master withheld Kelvin on 1/1 and always used selector 15 on 2/1; the reference offers 2000..9000 K on both "
    "screens, choosing flagged 02, masked 0b or 15 from hardware and firmware, independently of protocol ID"
)
H6117_NORMAL_TEMPLATES = (
    "master offered generic layered template 501; the reached normal editor offers thirteen variants 20..32, "
    "started through scene 2002, not that template"
)
H6117_PART_BRIGHTNESS = (
    "master granted paint and part brightness by protocol ID alone; the reached RGBIC screen requires hardware "
    "1.00.02 before either is admitted, even on 2/1"
)
H6117_EXPANDED_MUSIC = (
    "master granted companion music at firmware 1.07 on hardware 1.00.00; the reference's early RGBIC screen "
    "requires hardware 1.00.02 as well as firmware 1.07"
)
H6117_UNLISTED_CONTROLLER = (
    "master refused an unlisted protocol or hardware controller; the reference chooses its screen by hardware "
    "and the rebuild resolves an unlisted protocol to its newest listed controller"
)
H6117_EARLY_UPLOAD_LABELS = (
    "pact1.1-fw1.02.02-hw1.00.01",
    "pact1.1-fw1.02.03-hw1.00.01",
    "pact1.1-fw1.03.17-hw1.00.01",
    "pact1.1-fw1.03.18-hw1.00.01",
    "pact1.1-fw1.03.18-hw1.00.02",
    "pact1.1-fw1.03.99-hw1.00.02",
    "pact1.1-fw1.04.00-hw1.00.02",
    "pact1.1-fw1.05.99-hw1.00.02",
    "pact1.1-fw1.06.00-hw1.00.01",
    "pact1.1-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.99-hw1.00.02",
    "pact1.1-fw1.07.00-hw1.00.00",
    "pact1.1-fw1.07.00-hw1.00.02",
)
H6117_UNLISTED_LABELS = (
    "pact0.1-fw1.06.00-hw1.00.02",
    "pact1.0-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.00-hw2.01.00",
    "pact1.1-fw2.04.00-hw1.00.00",
    "pact1.1-fw2.04.00-hw2.01.00",
    "pact2.1-fw4.01.00-hw4.00.00",
)
H6117_UNLISTED_SECTIONED_LABELS = (
    "pact0.1-fw1.06.00-hw1.00.02",
    "pact1.0-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.00-hw2.01.00",
    "pact1.1-fw2.04.00-hw2.01.00",
    "pact2.1-fw4.01.00-hw4.00.00",
)
H6127_BOARD_02 = ("pact1.1-fw1.06.00-hw1.00.02", "pact1.1-fw1.07.00-hw1.00.02")
H6127_NORMAL_MASKED = (
    "pact1.1-fw1.04.00",
    "pact1.1-fw1.05.99",
    "pact1.1-fw1.06.00-hw1.00.01",
    "pact1.1-fw1.07.00-hw1.00.00",
    *H6127_BOARD_02,
)
H6127_MASKED = ("pact1.1-fw1.03.01", "pact1.1-fw1.03.99", "pact1.2-fw1.03.01", *H6127_NORMAL_MASKED)
H6127_EXTENDED = ("pact1.1-fw1.06.00-hw1.00.03", "pact1.1-fw1.06.99", "pact1.1-fw1.07.00-hw1.00.03")
H6127_OUTSIDE_MUSIC_BANDS = (
    "pact10.1-fw2.04.00-hw2.00.99",
    "pact10.1-fw2.04.00-hw2.02.00",
    "pact10.1-fw2.04.00-hw2.99.99",
    "pact10.1-fw3.01.00-hw3.04.00",
    "pact10.1-fw3.01.00-hw3.04.99",
    "pact10.1-fw4.01.00-hw4.00.00",
)
H6127_UNLISTED = ("pact1.1-fw2.04.00", "pact10.4-fw2.04.00")
H6127_FULL = (*H6127_OUTSIDE_MUSIC_BANDS, *H6127_UNLISTED)
H6127_REMAP = (*H6127_FULL, "fw1.03.01-hw1.00.03")
H6127_SINGLE = ("effect.single-layer.template:single:0:0",)
H6127_NORMAL_LATER = (
    "pact10.1-fw2.03.99",
    "pact10.1-fw2.04.00-hw2.01.",
    "pact10.1-fw3.00.99",
    "pact10.1-fw3.01.00-hw3.00.",
    "pact10.1-fw3.01.00-hw3.03.",
    "pact10.1-fw3.01.00-hw3.05.",
    "pact10.1-fw3.01.00-hw3.99.",
)
H6127_REFERENCE_DIFFERENCES = (
    (
        (*H6127_NORMAL_MASKED, *H6127_EXTENDED),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        NORMAL_TEMPLATES,
    ),
    (
        (
            "fw1.01.16",
            "fw1.03.00",
            "pact1.1-fw1.01.16",
            "pact1.1-fw1.01.19",
            "pact1.1-fw1.01.20",
            "pact1.1-fw1.03.00",
            "pact1.2-fw1.03.00",
            *H6127_MASKED,
            *H6127_EXTENDED,
            *H6127_NORMAL_LATER,
            "pact10.2-fw2.04.00",
            "pact10.3-fw2.04.00",
        ),
        H6127_SINGLE,
        "refused",
        "master supplied slot zero; the normal editor allocates DIY destinations 1 through 240",
    ),
    (
        H6127_MASKED,
        ("color_temp.",),
        "extra",
        "masked colour carries temperature before section brightness becomes available",
    ),
    (
        H6127_BOARD_02,
        ("scene.awaken c", "scene.green reign"),
        "refused",
        "master converted layer flags below 1.00.03; the 1/1 catalogue excludes format 1 on these boards",
    ),
    (
        (*H6127_EXTENDED, *H6127_NORMAL_LATER, "pact10.2-", "pact10.3-"),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        H6127_REMAP,
        ("brightness.1", "brightness.50", "query.brightness", "query.colour_mode", *H6102_RGB_MUSIC, "scene.sunrise"),
        "extra",
        "master limited these to power; firmware 1.03.01 selects the sectioned controller independently of music",
    ),
    (
        H6127_REMAP,
        (
            "query.segments.1",
            "query.segments.2",
            "query.segments.3",
            "query.segments.4",
            "segment.color.all",
            "segment.color.half",
            "segment.color.first",
            "segment.color.two_groups",
            "color_temp.",
        ),
        "extra",
        "the remapped controller reads fifteen sections and supports masked or extended temperature and RGB",
    ),
    (
        (*H6127_OUTSIDE_MUSIC_BANDS, "pact10.4-"),
        ("brightness.0",),
        "extra",
        "the modern brightness register accepts zero percent",
    ),
    (
        ("pact10.4-",),
        ("boolean.gradual.",),
        "extra",
        "unlisted-ID fallback uses 10/3 blending for unregistered 10/4; not a verified 10/4 command",
    ),
    (
        (*H6127_OUTSIDE_MUSIC_BANDS, "pact1.1-fw2.04.00"),
        ("boolean.gradual.",),
        "extra",
        "blending uses the advertised 1/1 or 10/1 register regardless of enhanced music bands",
    ),
    (
        H6127_FULL,
        ("query.segments.5", "segment.brightness."),
        "extra",
        "extended colour grants section brightness, three records per page and paint on these versions",
    ),
    (
        H6127_FULL,
        H6102_SCENES,
        "extra",
        "these versions pass the remapped scene gate independently of music",
    ),
    (
        (*H6127_OUTSIDE_MUSIC_BANDS, "pact10.4-"),
        ("effect.advanced.template:native-diy:501",),
        "extra",
        "the later controller offers generic layered templates independently of music",
    ),
    (
        H6127_UNLISTED,
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "extra",
        "the remapped controller admits companion music on these firmware and hardware versions",
    ),
)

H6125_ORIGINAL = ("pact1.1-fw1.03.00", "pact1.2-fw1.03.00")
H6125_LOCAL = ("pact1.1-fw1.03.01-hw1.", "pact1.1-fw1.03.99")
H6125_FORMAT_ZERO = (
    "pact1.1-fw1.04.",
    "pact1.1-fw1.05.",
    "pact1.1-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.07.00-hw1.00.00",
    "pact1.2-fw1.03.01",
)
H6125_EXTENDED = (
    "pact1.1-fw1.06.00-hw1.00.03",
    "pact1.1-fw1.06.99",
    "pact1.1-fw1.07.00-hw1.00.03",
    "pact1.1-fw1.07.00-hw1.00.04",
)
H6125_PERCENT = (
    "pact10.1-fw2.03.99",
    "pact10.1-fw2.04.00-hw2.01.",
    "pact10.1-fw3.00.99",
    "pact10.1-fw3.01.00-hw3.00.",
    "pact10.1-fw3.01.00-hw3.03.",
    "pact10.1-fw3.01.00-hw3.05.",
    "pact10.1-fw3.01.00-hw3.99.",
    "pact10.2-",
    "pact10.3-",
)
H6125_REGISTER = (*H6125_ORIGINAL, *H6125_LOCAL, *H6125_FORMAT_ZERO, *H6125_EXTENDED)
H6125_REFERENCE_DIFFERENCES = (
    (H6125_FORMAT_ZERO, ("scene.awaken c", "scene.green reign"), "refused", CATALOGUE_FORMAT_ONE),
    (
        H6125_ORIGINAL,
        ("=query.segments.1", "=query.segments.2", "=query.segments.3", "=query.segments.4"),
        "refused",
        "master queried four segment pages on 1/1 and 1/2; before firmware 1.03.01 the reference uses a composite "
        "status read on these controllers, even though individual sections are writable",
    ),
    (
        tuple(f"=pact1.1-fw{firmware}-hw1.00.04" for firmware in ("1.03.01", "1.04.00", "1.06.99", "1.07.00")),
        ("=brightness.1", "=brightness.50"),
        "differs",
        "the active brightness control uses 6..254 on 1.x hardware; the 20 minimum belongs to a separate effect route",
    ),
    (H6125_REGISTER, ("boolean.gradual.",), "differs", "the 1/x controller reads and writes 14, not A3"),
    (
        (*H6125_ORIGINAL, *H6125_LOCAL, *H6125_FORMAT_ZERO),
        ("color_temp.",),
        "extra",
        "the masked RGB writer sends the selected white's preview colour before section brightness is available",
    ),
    (
        H6125_LOCAL,
        ("scene.halloween-a", "scene.work [legacy]"),
        "refused",
        "the local scene list before 1.04.00 on 1/1 contains neither selector 110 nor 249",
    ),
    (
        (*H6125_EXTENDED, *H6125_PERCENT, *H6125_FORMAT_ZERO),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        NORMAL_TEMPLATES,
    ),
    (
        (*H6125_REGISTER, *H6125_PERCENT),
        ("effect.single-layer.template:single:0:0",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        (*H6125_EXTENDED, *H6125_PERCENT),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        ("pact1.1-fw1.03.01-hw2.01.00", *H6127_FULL),
        (
            "boolean.gradual.",
            "brightness.1",
            "brightness.50",
            "query.brightness",
            "query.colour_mode",
            "query.segments.1",
            "query.segments.2",
            "query.segments.3",
            "query.segments.4",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
            "color_temp.",
            "scene.sunrise",
            *H6102_RGB_MUSIC,
        ),
        "extra",
        "master withheld the remapped controller outside its board list; firmware selects it independently of music",
    ),
    (
        H6127_FULL,
        ("query.segments.5", "segment.brightness.", *H6102_SCENES),
        "extra",
        "section brightness and catalogue admission use their own version checks, not the companion music bands",
    ),
    (
        (*H6127_OUTSIDE_MUSIC_BANDS, "pact10.4-"),
        ("brightness.0",),
        "extra",
        "the percentage controller permits zero, including the unlisted-ID 10/3 fallback for 10/4",
    ),
    (
        H6127_UNLISTED,
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "extra",
        "1/1 passes the firmware gate and unlisted 10/4 uses the unlisted-ID 10/3 fallback on a qualifying board",
    ),
)

H6117_REFERENCE_DIFFERENCES = (
    (H6117_UNLISTED_LABELS, ("boolean.gradual.",), "extra", H6117_UNLISTED_CONTROLLER),
    (
        ("pact1.1-fw1.04.00-hw1.00.02", "pact1.1-fw1.05.99-hw1.00.02", "pact2.1-fw1.04.00-hw1.00.02"),
        ("scene.awaken c", "scene.green reign"),
        "refused",
        "format-1 scenes require firmware 1.06.00; format-0 uploads start at 1.04.00 on these boards",
    ),
    (
        (
            "pact1.1-fw1.02.02-hw1.00.01",
            "pact1.1-fw1.02.03-hw1.00.01",
            "pact1.1-fw1.03.17-hw1.00.01",
            "pact2.1-fw1.03.17-hw1.00.01",
        ),
        ("boolean.gradual.",),
        "refused",
        "the Colour screen requires hardware 1.00.02 or firmware 1.03.18 for gradual switching",
    ),
    (
        (*H6117_EARLY_UPLOAD_LABELS, "pact2.1-fw1.", "pact2.1-fw2.", "pact2.1-fw3."),
        ("effect.single-layer.template:single:0:0",),
        "refused",
        "master supplied slot zero; the normal editor allocates DIY destinations 1 through 240",
    ),
    (
        (
            "pact1.1-fw1.02.02-hw1.00.01",
            "pact1.1-fw1.02.03-hw1.00.01",
            "pact1.1-fw1.03.17-hw1.00.01",
            "pact1.1-fw1.03.18-hw1.00.01",
            "pact1.1-fw1.06.00-hw1.00.01",
            "pact1.1-fw1.07.00-hw1.00.00",
            "pact2.1-fw1.03.17-hw1.00.01",
            "pact2.1-fw1.03.18-hw1.00.01",
        ),
        ("music.energetic", "music.rhythm", "music.rolling", "music.spectrum", "effect.music.template:music:energetic"),
        "differs",
        H6117_OLD_SCREEN,
    ),
    (
        (
            "pact1.1-fw1.03.18-hw1.00.02",
            "pact1.1-fw1.03.99-hw1.00.02",
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
        ),
        ("music.rolling", "music.spectrum"),
        "differs",
        H6117_EARLY_MUSIC,
    ),
    (
        (
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.04.",
            "pact2.1-fw1.06.",
            "pact2.1-fw1.07.",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        ),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        H6117_NORMAL_TEMPLATES,
    ),
    (
        (
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.04.",
            "pact2.1-fw1.06.",
            "pact2.1-fw1.07.",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        ),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        ("pact2.1-fw1.03.17-hw1.00.01", "pact2.1-fw1.03.18-hw1.00.01"),
        ("effect.single-layer.template:paint",),
        "refused",
        H6117_PART_BRIGHTNESS,
    ),
    (
        ("pact2.1-fw1.03.18-hw1.00.01",),
        ("segment.brightness.",),
        "refused",
        H6117_PART_BRIGHTNESS,
    ),
    (
        ("pact1.1-fw1.07.00-hw1.00.00",),
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "refused",
        H6117_EXPANDED_MUSIC,
    ),
    (
        ("pact1.1-fw1.02.02-hw1.00.01", "pact1.1-fw1.02.03-hw1.00.01", "pact1.1-fw1.03.17-hw1.00.01"),
        ("color_temp.",),
        "extra",
        H6117_KELVIN,
    ),
    (
        (
            *H6117_UNLISTED_LABELS,
            "pact1.1-fw1.03.18-hw1.00.01",
            "pact1.1-fw1.03.18-hw1.00.02",
            "pact1.1-fw1.03.99-hw1.00.02",
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.01",
            "pact1.1-fw1.07.00-hw1.00.00",
        ),
        ("color_temp.",),
        "extra",
        H6117_KELVIN,
    ),
    (("pact2.1-fw1.03.17-hw1.00.01",), ("color_temp.",), "differs", H6117_KELVIN),
    (
        ("pact2.1-fw1.03.18-hw1.00.01", "pact2.1-fw1.04.00-hw1.00.02"),
        ("color_temp.",),
        "differs",
        H6117_KELVIN,
    ),
    (
        H6117_UNLISTED_LABELS,
        (
            "brightness.1",
            "brightness.50",
            "query.brightness",
            "query.colour_mode",
            "rgb.",
            "scene.sunrise",
            "effect.music.template:music:energetic",
            "music.energetic",
            "music.rhythm",
            "music.rolling",
            "music.spectrum",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        ),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        H6117_UNLISTED_SECTIONED_LABELS,
        (
            "scene.awaken c",
            "scene.dracarys",
            "scene.green reign",
            "scene.halloween-a",
            "segment.brightness.",
        ),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        ("pact2.1-fw4.01.00-hw4.00.00",),
        ("brightness.0",),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        ("pact1.1-fw2.04.00-hw2.01.00",),
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
)
H6139_ORIGINAL_CONTROLLER = (
    "Rebuild uses its no-ID controller when there is no qualified protocol ID; master "
    "refused a lamp without an ID unless its name or exact versions marked the original controller."
)
H6139_MUSIC_COMPANIONS = (
    "The reference names companion mode 0x31 shiny, not radiant, and defaults bloom and shiny to its seven-colour "
    "music palette, which the rebuild sends; master sent one red colour."
)
CATALOGUE_MARKER = (
    "master sent the catalogue's leading 50; the reference checks it, drops it and sends the rest.  An H60A6 owner "
    "saw paint drawn one byte early with it and correctly without it (#862)"
)
ENERGETIC_BODY = "the reference uploads the energetic colours before selecting the mode; master only selected it"
_LIGHT_COUNTS = ("geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
SLEEP_SCENE_UPLOAD = "master only selected the eight sleep scenes; the reference uploads each one first"
PICKER_KELVIN = (
    "the reachable whole-colour picker repeats its temperature-table RGB in the direct and companion fields; "
    "master left the direct RGB field at its generic default"
)
H6159_CURRENT_ROUTE = (
    "the reachable protocol 2/1 route offers scene options and both inline music styles at every firmware; "
    "master applied the no-ID firmware 1.03.00 gate to it"
)
H6159_NO_ID = (
    "the reachable SKU route supports the no-ID lamp by its reported versions; master restricted an unqualified "
    "no-ID controller to power"
)
H6159_MUSIC_BODY = (
    "Bloom defaults to the seven-colour music palette; master uploaded one red entry with the same timing"
)
H6159_MUSIC_NAME = (
    "the reachable 0x31 preset is Shiny; master's Radiant name is a deferred legacy alias, not a second model mode"
)
H6181_NO_ID = (
    "Without a qualified ID the original controller still reads brightness and mode, takes register brightness "
    "and whole-light colour and offers built-in scenes on first-generation hardware. Master required an ID."
)
HDMI_GATE = "Master transposed Wi-Fi firmware and hardware; only hardware 2.01.11 with firmware >=2.02.11 adds HDR."
REPORTED_ZERO = "the reference sends a reported brightness of zero back; Home Assistant still asks for at least one"
LISTED_PROTOCOL_ONLY = "The reference offers music and DIY only to a lamp reporting its listed protocol."
SECTION_WHITE = "The reference offers white on whole lamps only for this product type; master also sent it to sections."
_SECTION_WHITE_REFUSED = {
    "H1AB2": ("", ("", "geometry.ic1.", "geometry.ic9.", "geometry.ic21.")),
    "H605C": ("", ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")),
    "H8604": ("pact", ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")),
    **dict.fromkeys(("H617A", "H617C", "H617E", "H617F", "H618A", "H619A"), ("", ("",))),
}
KNOWN_FAILURES: tuple[tuple[str, str, str, str, str], ...] = (
    *(
        (sku, label, prefix, "refused", LISTED_PROTOCOL_ONLY)
        for sku, labels in {
            **dict.fromkeys(("H617A", "H617C", "H617E", "H617F", "H619A"), ("fw",)),
            "H618A": ("modern", "legacy", "fw"),
        }.items()
        for label in labels
        for prefix in ("music.", "effect.music.", "effect.advanced.template:native-diy:501")
    ),
    *(
        ("H618A", label, "effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES)
        for label in ("pact3-hw3", "pact3.1-")
    ),
    *(
        (sku, label, f"{prefix}segment.color_temp.", "refused", SECTION_WHITE)
        for sku, (label, prefixes) in _SECTION_WHITE_REFUSED.items()
        for prefix in prefixes
    ),
    *(
        ("H6117", label, "segment.color_temp.", "refused", SECTION_WHITE)
        for label in (
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.03.18",
            "pact2.1-fw1.04.00",
            "pact2.1-fw1.06.00",
            "pact2.1-fw1.07.00",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        )
    ),
    *(
        (sku, label, name, "differs", "The extended music page starts Energetic in fixed red; master sent automatic.")
        for sku, label in (
            ("H6072", "pact1.1-fw1.03.00"),
            ("H6072", "pact2.1-fw2.02.00"),
            ("H6072", "pact2.1-fw2.04."),
            ("H6076", "pact1.1-fw1.02.00"),
            ("H6076", "pact2.1-fw1.02.00"),
        )
        for name in ("=music.energetic", "=music.energetic.sensitivity_50", "=effect.music.template:music:energetic")
    ),
    *(
        ("H6127", label, "segment.color_temp.", "refused", SECTION_WHITE)
        for label in (*H6127_EXTENDED, *H6127_NORMAL_LATER, "pact10.2-", "pact10.3-")
    ),
    *((sku, "", "=brightness.0", "extra", REPORTED_ZERO) for sku in ("H600A", "H6093")),
    *(
        (sku, f"=pact1.1-fw{firmware}-hw2.01.00", "=brightness.0", "extra", REPORTED_ZERO)
        for sku, firmware in (
            ("H6102", "2.04.00"),
            ("H6117", "1.06.00"),
            ("H6117", "2.04.00"),
            ("H6125", "1.03.01"),
            ("H6125", "2.04.00"),
            ("H6127", "2.04.00"),
        )
    ),
    *(
        (
            "H6102",
            "=pact1.1-fw2.04.00-hw2.01.00",
            f"=brightness.{level}",
            "differs",
            "from firmware 1.03.01 hardware 2.x uses percentages; master selected 20-254 by protocol 1/1",
        )
        for level in (1, 50, 100)
    ),
    *(
        (
            "H6102",
            f"=pact10.{code}-fw2.04.00-hw1.00.0{board}",
            f"=brightness.{level}",
            "refused" if level == 0 else "differs",
            "hardware 1.x uses the 20-254 register with a minimum of 1%; master used percentages including zero",
        )
        for code in (1, 2)
        for board in (1, 2)
        for level in (0, 1, 50, 100)
    ),
    ("H8604", "pact", "=video.relative_brightness", "refused", RETAINED_EDGE_PAIR),
    ("H605C", "pact1.1-fw1.00.12-wifi-fw1.00.08-", "=video.relative_brightness", "refused", RETAINED_EDGE_PAIR),
    ("H6093", "", "color_temp.", "refused", "master exposed compatibility Kelvin without a native projector control"),
    ("H6093", "", "effect.advanced.template:projector:", "refused", "projector layer authoring is not implemented"),
    ("H6093", "", "effect.single-layer.template:projector:", "refused", "projector layer authoring is not implemented"),
    *(
        ("H8604", "pact", f"{prefix}effect.single-layer.template:{template}", "refused", DIY_DESTINATION_FROM_ONE)
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for template in ("single:0:0", "paint")
    ),
    *(
        ("H8604", "=pact1.1-wifi-fw2.01.11-hw2.02.11", key, kind, HDMI_GATE)
        for key, kind in (
            ("video.mode.", "differs"),
            ("video.saturation_register", "refused"),
            ("video.color_calibration_red", "refused"),
        )
    ),
    *(
        (
            "H8604",
            label,
            "video.mode.",
            "extra",
            "Without Wi-Fi versions the reference uses inline saturation; master refused video.",
        )
        for label in ("=pact1.1", "=pact2.1", "=pact3.1")
    ),
    *(
        ("H8604", "unidentified", f"{prefix}{key}", "extra", H6046_NO_PROTOCOL)
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for key in (
            "color_temp.",
            "effect.music.template:music:energetic",
            "music.",
            "query.segments.",
            "rgb.",
            "scene.",
            "segment.brightness.",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        )
    ),
    *(
        ("H8604", "unidentified", key, "extra", H6046_NO_PROTOCOL)
        for key in (
            "boolean.gradual.",
            "dreamview.same_brightness",
            "dreamview.saturation",
            "dreamview.sound",
            "dreamview.switch_group",
            "power_on_behaviour.query",
            "query.colour_mode",
            "video.black_border.",
            "video.blank_screen.",
            "=video.color_calibration",
            "video.hdmi_input",
            "video.hdmi_box_light",
            "video.mode.",
            "video.relative_brightness",
            "video.sensitivity",
        )
    ),
    *(
        (
            "H6182",
            label,
            name,
            "extra",
            "Original profile grants commands master withheld for an absent controller or partial pair.",
        )
        for label in ("fw1.02.16-", "original-controller-name-pact1.none-")
        for name in (
            "=brightness.1",
            "=brightness.50",
            "=brightness.100",
            "query.brightness",
            "query.colour_mode",
            "rgb.",
            "color_temp.",
            "music.dynamic",
            "effect.music.template:music:dynamic",
        )
    ),
    *(
        ("H6182", label, "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE)
        for label in (
            "original-controller-name-fw",
            "original-controller-name-hw",
            "original-controller-versions-fw",
            "pact2.1-",
        )
    ),
    ("H6182", "pact2.1-", "color_temp.", "differs", PICKER_KELVIN),
    *(
        (
            "H6182",
            "pact2.1-fw1.03.00-hw1.",
            "=brightness." + level,
            kind,
            "The later controller writes a percentage even on a first-generation board, rather than a register.",
        )
        for level, kind in (("0", "extra"), ("1", "differs"), ("50", "differs"), ("100", "differs"))
    ),
    *(
        ("H6182", "pact2.1-fw2.04.00-hw" + board, name, kind, H6139_MUSIC_COMPANIONS)
        for board in ("2.01.", "3.00.", "3.03.", "3.05.", "3.99.")
        for name, kind in (("music.bloom", "differs"), ("music.radiant", "refused"))
    ),
    *(
        (
            "H6182",
            "original-controller-name-hw2.",
            name,
            "refused",
            "The original controller cannot upload catalogue scenes even on second-generation hardware.",
        )
        for name in ("scene.disco", "scene.dusk")
    ),
    ("H6181", "original-controller-name-fw", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6181", "original-controller-versions-plaintext", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H6181", label, name, "extra", H6181_NO_ID)
        for label in ("fw1.03.00-hw1.00.03", "original-controller-name-pact1.none", "original-controller-versions-fw")
        for name in (
            "brightness.1",
            "brightness.5",
            "color_temp.",
            "query.brightness",
            "query.colour_mode",
            "rgb.",
            "scene.sunrise",
        )
    ),
    ("H6181", "pact10.1-", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6181", "pact10.2-", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H6181", "pact10.1-fw2.04.00-hw" + board, name, kind, H6139_MUSIC_COMPANIONS)
        for board in ("2.01.", "3.00.", "3.03.", "3.05.", "3.99.")
        for name, kind in (("music.bloom", "differs"), ("music.radiant", "refused"))
    ),
    *(
        (
            "H605C",
            "",
            f"{prefix}effect.single-layer.template:{template}",
            "refused",
            "The normal editor allocates destinations 1 through 240 rather than activating the recorded slot zero.",
        )
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
        for template in ("single:0:0", "paint")
        if prefix or template != "paint"
    ),
    *(
        (
            "H605C",
            f"pact1.1-fw1.00.12-wifi-fw1.00.{wifi}-",
            f"{prefix}effect.video.template:video:movie",
            "extra",
            "Movie preserves the observed settings; master required a blank-screen reset before Wi-Fi 1.00.08.",
        )
        for wifi in ("03", "04", "07")
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
    ),
    *(
        (
            "H6097",
            "pact",
            f"={prefix}segment.brightness.first.{level}",
            "differs",
            "Master addressed section 1 alone (mask 01); the reference sets the first brightness zone "
            "as sections 1 through 3 (mask 07), independent of physical light count.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for level in (1, 100)
    ),
    *(
        (
            sku,
            f"={label}",
            f"=effect.single-layer.template:{template}",
            "refused",
            DIY_DESTINATION_FROM_ONE,
        )
        for sku, labels in {
            "H617A": ("fw1.06.00-hw1.00.01", "fw1.5", "fw1.6-hw1.0.2", "fw1.6-hw1.0.3"),
            "H617C": ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01", "fw1.06.00-hw1.00.02"),
            "H617E": ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01", "fw1.06.00-hw1.00.02"),
            "H617F": ("fw1.05.99-hw1.00.03", "fw1.06.00-hw1.00.02", "fw1.06.00-hw1.00.03"),
            "H618A": ("fw1.06.00-hw1.00.01", "legacy", "modern", "pact3-hw3", "pact3.1-fw1.05.00-hw2.99.99"),
            "H619A": ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01", "fw1.06.00-hw1.00.02"),
        }.items()
        for label in labels
        for template in ("paint", "single:0:0")
    ),
    ("H6022", "unidentified", "rgb.", "differs", "Whole-lamp RGB uses selector 0x0d, not a 15-section mask."),
    ("H6022", "unidentified", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        (
            "H6022",
            "unidentified",
            name,
            "differs",
            "The matrix scene replaces the catalogue prefix with 0x5a before upload; master retained 0x41.",
        )
        for name in ("scene.halloween", "scene.sunrise")
    ),
    (
        "H6022",
        "unidentified",
        "color_temp.",
        "differs",
        "The Kelvin slider sends selector 0x0d with black direct RGB and a Kelvin companion, without a section mask.",
    ),
    (
        "H6022",
        "unidentified",
        "query.segments.",
        "refused",
        "The detail connection reads whole-lamp mode and adds no segment-page controllers.",
    ),
    *(
        (
            "H6022",
            "unidentified",
            name,
            "refused",
            "The ordinary colour editor has one piece and writes whole-lamp colour; master exposed 15 sections.",
        )
        for name in (
            "segment.brightness.",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        )
    ),
    (
        "H60B2",
        "unidentified",
        "music.hopping",
        "differs",
        "The reference starts Hopping with base RGB 1,1,1; master sent black.",
    ),
    (
        "H60B2",
        "unidentified",
        "scene.macaron colors",
        "differs",
        "The reference uploads the current stock body unchanged; master recorded an older body for the same effect.",
    ),
    ("H66A0", "unidentified", "video.relative_brightness", "refused", RETAINED_EDGE_PAIR),
    *(
        (
            "H66A0",
            "unidentified",
            f"{prefix}effect.single-layer.template:{template}",
            "refused",
            "The normal palette and paint editors use the saved destination or allocate 1 through 240. "
            "Master replaced the recorded destination zero with 254.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for template in ("single:0:0", "paint")
    ),
    (
        "H66A0",
        "unidentified",
        "video.white_balance",
        "refused",
        "The reachable white-balance dialog offers calibration, not master's scalar position.",
    ),
    (
        "H66A0",
        "unidentified",
        "video.blank_screen.on",
        "differs",
        "Without a current policy the reference normalises the same-tone delay to 300 seconds; master used 120.",
    ),
    (
        "H66A0",
        "unidentified",
        "video.mode.",
        "refused",
        "Master recorded Boolean capture areas, not the four-style picture selection the reference takes.",
    ),
    *(
        (
            "H66A0",
            "unidentified",
            f"{prefix}effect.video.template:video:movie",
            "extra",
            "Master seeded scalar white balance and register defaults; switching movie mode retains those settings.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
    ),
    *(
        ("H6097", "unidentified", f"{prefix}{key}", "extra", H6097_NO_PROTOCOL)
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for key in (
            "color_temp.",
            "effect.music.template:music:energetic",
            "music.",
            "query.segments.",
            "rgb.",
            "scene.",
            "segment.brightness.",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
            "segment.color_temp.",
        )
    ),
    *(
        ("H6097", "unidentified", key, "extra", H6097_NO_PROTOCOL)
        for key in (
            "dreamview.same_brightness",
            "dreamview.saturation",
            "dreamview.sound",
            "dreamview.switch_group",
            "power_on_behaviour.query",
            "query.colour_mode",
            "video.",
        )
    ),
    *(
        (
            "H6097",
            "pact",
            f"{prefix}effect.single-layer.template:{template}",
            "refused",
            "Master mapped slot zero to 254; the reference editor allocates a saved destination from 1 to 240.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for template in ("single:0:0", "paint")
    ),
    *(
        (
            "H6097",
            "pact",
            f"{prefix}effect.video.template:video:movie",
            "extra",
            "Master forced full-screen capture, saturation 100, sound off and softness 50, and seeded white balance, "
            "edge brightness and blank-screen defaults. The reference preserves current settings, normalises capture "
            "to 8 or 9 and changes only the mode. Without state it uses capture 8, saturation 50, sound off and "
            "softness 50. The difference is compiled settings, not an extra command.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
    ),
    *(
        (
            "H6099",
            "",
            f"music.{mode}",
            "differs",
            "Without a recorded count master skipped the companion upload; "
            "the reference uses the product's nominal 50 lights when the device-list count is absent.",
        )
        for mode in ("day_and_night", "fountain", "hopping", "piano_keys", "separation")
    ),
    *(
        (
            "H6099",
            "",
            f"{prefix}effect.single-layer.template:{template}",
            "refused",
            "The reference editor uses the saved destination or allocates one from 1 through 240; "
            "master replaced the recorded slot zero with 254.",
        )
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
        for template in ("single:0:0", "paint")
        if prefix or template != "paint"
    ),
    *(
        (
            "H6099",
            "",
            f"{prefix}effect.video.template:video:movie",
            "extra",
            "Master populated the movie template with a white-balance position and separate register defaults; "
            "the reference switches picture mode without changing those registers.",
        )
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
    ),
    *(
        ("H6159", label, "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE)
        for label in ("original-controller-name-fw", "original-controller-versions-fw")
    ),
    *(
        (
            "H6159",
            label,
            key,
            "refused",
            "The original single music control has no named style; master exposed it under dynamic.",
        )
        for label in ("original-controller-name-fw1.00.10", "pact1.1-fw1.02")
        for key in ("music.dynamic", "effect.music.template:music:dynamic")
    ),
    *(
        ("H6159", label, key, kind, reason)
        for label in ("original-controller-name-fw1.07", "original-controller-versions-fw1.07")
        for key, kind, reason in (
            ("music.bloom", "differs", H6159_MUSIC_BODY + "; the original controller starts it with 0x0e, not 0x13"),
            ("music.radiant", "refused", H6159_MUSIC_NAME),
        )
    ),
    ("H6159", "pact1.1-fw1.07", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact1.1-fw1.07", "music.radiant", "refused", H6159_MUSIC_NAME),
    *(
        (
            "H6159",
            "original-controller-name-pact1.none",
            key,
            "extra",
            "A type without a code does not select the later controller. The original SKU route still operates; "
            "master limited the incomplete pair to power.",
        )
        for key in (
            "brightness.1",
            "brightness.50",
            "query.brightness",
            "query.colour_mode",
            "color_temp.",
            "effect.music.",
            "music.bloom",
            "music.dynamic",
            "music.soft",
            "rgb.",
            "scene.",
        )
    ),
    ("H6159", "pact1.1", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6159", "pact2.1", "color_temp.", "differs", PICKER_KELVIN),
    *(
        (sku, label, "color_temp.", "differs", PICKER_KELVIN)
        for sku in ("H6138", "H6139", "H6181")
        for label in ("pact10.1-", "pact10.2-")
    ),
    ("H6138", "pact10.3-", "color_temp.", "differs", UNLISTED_PROTOCOL),
    ("H6139", "pact10.3-", "color_temp.", "differs", UNLISTED_PROTOCOL),
    ("H6179", "pact1.1", "color_temp.", "differs", PICKER_KELVIN),
    ("H6159", "pact2.1", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6159", "pact2.1-fw1.02", "scene.disco", "extra", H6159_CURRENT_ROUTE),
    ("H6159", "pact2.1-fw1.02", "scene.dusk", "extra", H6159_CURRENT_ROUTE),
    ("H6159", "pact2.1-fw1.02", "music.soft", "extra", H6159_CURRENT_ROUTE),
    ("H6159", "pact2.1-fw2.04.00-hw2.01", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact2.1-fw2.04.00-hw3.00", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact2.1-fw2.04.00-hw3.03", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact2.1-fw2.04.00-hw3.05", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact2.1-fw2.04.00-hw3.99", "music.bloom", "differs", H6159_MUSIC_BODY),
    ("H6159", "pact2.1-fw2.04.00-hw2.01", "music.radiant", "refused", H6159_MUSIC_NAME),
    ("H6159", "pact2.1-fw2.04.00-hw3.00", "music.radiant", "refused", H6159_MUSIC_NAME),
    ("H6159", "pact2.1-fw2.04.00-hw3.03", "music.radiant", "refused", H6159_MUSIC_NAME),
    ("H6159", "pact2.1-fw2.04.00-hw3.05", "music.radiant", "refused", H6159_MUSIC_NAME),
    ("H6159", "pact2.1-fw2.04.00-hw3.99", "music.radiant", "refused", H6159_MUSIC_NAME),
    ("H6159", "fw1.07.02", "brightness.1", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "brightness.50", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "query.brightness", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "query.colour_mode", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "color_temp.", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "rgb.", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "scene.", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "music.dynamic", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "music.soft", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "music.bloom", "extra", H6159_NO_ID),
    ("H6159", "fw1.07.02", "effect.music.", "extra", H6159_NO_ID),
    *(
        ("H6138", label, "effect.single-layer.template:single:0:0", "refused", reason)
        for label, reason in (
            *(
                (label, "Editor Apply uses its allocated DIY code (1-240); master substituted FE for request zero.")
                for label in (
                    "original-controller-name-fw",
                    "original-controller-versions",
                    "pact1.1-",
                    "pact10.0-",
                    "pact10.1-",
                    "pact10.2-",
                )
            ),
            ("pact10.3-", "The unlisted-pair fallback requires an allocated DIY code; master substituted FE for zero."),
        )
    ),
    *(
        (
            "H6138",
            label,
            name,
            "extra",
            "Without a protocol ID the reference opens the original H6138 controls; master withheld these operations.",
        )
        for label in ("fw1.07.02-hw1.00.01", "original-controller-name-pact1.none")
        for name in (
            "=brightness.1",
            "brightness.100",
            "brightness.50",
            "color_temp.",
            "rgb.",
            "music.dynamic",
            "music.soft",
            "music.bloom",
            "effect.music.",
            "scene.",
            "query.brightness",
            "query.colour_mode",
        )
    ),
    *(
        ("H6138", "pact10.3-", name, kind, UNLISTED_PROTOCOL)
        for name, kind in (
            ("music.dynamic", "extra"),
            ("music.soft", "extra"),
            ("music.bloom", "extra"),
            ("effect.music.", "extra"),
        )
    ),
    *(
        ("H6138", label, name, kind, reason)
        for label in (
            "original-controller-name-fw1.07",
            "original-controller-versions",
            "pact1.1-fw1.07",
            "pact10.0-",
            "pact10.2-fw2.04.00-hw2.01.",
            *(f"pact10.1-fw2.04.00-hw{band}." for band in ("2.01", "3.00", "3.03", "3.05", "3.99")),
        )
        for name, kind, reason in (
            ("music.bloom", "differs", "The reference defaults bloom to seven colours; master sent only red."),
            ("music.radiant", "refused", "The reference names selector 0x31 shiny, not radiant."),
        )
    ),
    ("H6139", "pact10.3", "music.dynamic", "extra", UNLISTED_PROTOCOL),
    ("H6139", "pact10.3", "music.soft", "extra", UNLISTED_PROTOCOL),
    ("H6139", "pact10.3", "music.bloom", "extra", UNLISTED_PROTOCOL),
    ("H6139", "pact10.3", "effect.music.", "extra", UNLISTED_PROTOCOL),
    ("H6139", "fw1.07.02", "brightness.1", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "brightness.5", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "rgb.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "color_temp.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "music.dynamic", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "music.soft", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "music.bloom", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "effect.music.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "query.brightness", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "query.colour_mode", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "fw1.07.02", "scene.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "brightness.1", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "brightness.5", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "rgb.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "color_temp.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "music.dynamic", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "music.soft", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "music.bloom", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "effect.music.", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "query.brightness", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "query.colour_mode", "extra", H6139_ORIGINAL_CONTROLLER),
    ("H6139", "original-controller-name-pact1.none", "scene.", "extra", H6139_ORIGINAL_CONTROLLER),
    *(
        ("H6139", label, name, kind, H6139_MUSIC_COMPANIONS)
        for label in ("original-controller-name-fw1.07", "pact1.1-fw1.07", "pact10.0")
        for name, kind in (("music.bloom", "differs"), ("music.radiant", "refused"))
    ),
    ("H6139", "original-controller-versions", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "original-controller-versions", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.2", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.2", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw2.01.", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw2.01.", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.00.", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.00.", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.03.", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.03.", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.05.", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.05.", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.99.", "music.bloom", "differs", H6139_MUSIC_COMPANIONS),
    ("H6139", "pact10.1-fw2.04.00-hw3.99.", "music.radiant", "refused", H6139_MUSIC_COMPANIONS),
    ("H6139", "original-controller-name-fw", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6139", "original-controller-versions", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H6139", label, "effect.single-layer.", "refused", reason)
        for label, reason in (
            ("pact10.1-", DIY_DESTINATION_FROM_ONE),
            ("pact10.2-", DIY_DESTINATION_FROM_ONE),
            *(
                (label, "The newest-listed fallback refuses DIY destination zero; master accepted it.")
                for label in ("pact1.1-", "pact10.0-", "pact10.3-")
            ),
        )
    ),
    ("H6046", "=pact1.1", "=query.colour_mode", "differs", H6046_MODE_QUERY),
    ("H6046", "=pact2.1", "=query.colour_mode", "differs", H6046_MODE_QUERY),
    ("H6046", "pact", "segment.color_temp.first", "differs", H6046_BAR_KELVIN),
    ("H6046", "unidentified", "boolean.left_bar_enabled.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "boolean.right_bar_enabled.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "color_temp.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "pact", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6046", "unidentified", "effect.music.template:music:energetic", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "music.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "query.colour_mode", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "query.segments.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "rgb.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "scene.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.brightness.", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.color.all", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.color.first", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.color.half", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.color.two_groups", "extra", H6046_NO_PROTOCOL),
    ("H6046", "unidentified", "segment.color_temp.", "extra", H6046_NO_PROTOCOL),
    ("H6053", "pact1.1-fw", "effect.single-layer.template:single:0:0", "refused", H6053_PALETTE_DESTINATION),
    ("H6053", "pact2.1-fw", "effect.single-layer.template:single:0:0", "refused", H6053_PALETTE_DESTINATION),
    *(
        ("H6053", label, "query.segments.1", "refused", H6053_PAIRED_STATUS)
        for label in (
            "fw1.00.10-hw0.00.00",
            "fw1.01.00-hw0.00.00",
            "pact1.1-fw1.00.11-hw1.00.00",
            "pact1.1-fw1.00.12-hw0.99.99",
            "pact1.1-fw1.01.00-hw0.00.00",
            "pact1.1-fw1.08.00-hw0.00.00",
            "pact2.1-fw1.00.10-hw0.00.00",
            "pact2.1-fw1.01.00-hw0.00.00",
            "pact2.1-fw1.08.00-hw0.00.00",
        )
    ),
    *(
        ("H6053", label, "segment.color_temp.first", "differs", H6053_BAR_KELVIN)
        for label in (
            "fw1.00.12-hw1.00.00",
            "pact1.1-fw1.00.12-hw1.00.00",
            "pact1.1-fw1.01.00-hw1.00.00",
            "pact1.1-fw1.08.00-hw1.00.00",
            "pact2.1-fw1.00.99-hw1.00.00",
            "pact2.1-fw1.01.00-hw1.00.00",
            "pact2.1-fw1.07.99-hw1.00.00",
            "pact2.1-fw1.08.00-hw1.00.00",
            "pact3.1-fw1.01.00-hw1.00.00",
        )
    ),
    *(
        ("H6053", label, name, "extra", H6053_BRIGHTNESS_WITHOUT_PROTOCOL_ID)
        for label in _H6053_NO_ID
        for name in ("brightness.0", "=brightness.1", "brightness.50", "brightness.100", "query.brightness")
    ),
    *(
        ("H6053", label, name, "extra", H6053_MUSIC_WITHOUT_PROTOCOL_ID)
        for label in _H6053_NO_ID
        for name in (
            "=music.beat",
            "=music.glitter",
            "=music.rainbow_ring",
            "=music.torch",
            "=music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.impact",
            "music.spray",
            "effect.music.template:music:energetic",
        )
    ),
    *(
        ("H6053", "fw1.01.00-hw0.00.00", name, "extra", H6053_SCENES_WITHOUT_PROTOCOL_ID)
        for name in ("scene.desert b", "scene.meteor", "scene.tunnel")
    ),
    *(
        ("H6053", "pact3.1-fw1.01.00-hw1.00.00", name, "extra", UNLISTED_PROTOCOL)
        for name in (
            "brightness.0",
            "=brightness.1",
            "brightness.50",
            "brightness.100",
            "query.brightness",
            "=music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.impact",
            "music.spray",
            "effect.music.template:music:energetic",
            "scene.desert b",
            "scene.meteor",
            "scene.tunnel",
        )
    ),
    *(
        ("H6102", label, name, kind, reason)
        for labels, names, kind, reason in H6102_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
    *(
        (sku, label, name, kind, reason)
        for sku, differences in (("H6125", H6125_REFERENCE_DIFFERENCES), ("H6127", H6127_REFERENCE_DIFFERENCES))
        for labels, names, kind, reason in differences
        for label in labels
        for name in names
    ),
    *(
        ("H6117", label, name, kind, reason)
        for labels, names, kind, reason in H6117_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
    ("H6179", "", "scene.disco", "refused", H6179_LOCAL_SCENES),
    ("H6179", "", "scene.dusk", "refused", H6179_LOCAL_SCENES),
    ("H6179", "", "scene.sunrise", "refused", H6179_LOCAL_SCENES),
    ("H6179", "pact", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H7029", "pact", f"{prefix}{name}", "refused", "the reference offers this light no music modes of its own")
        for prefix in ("", "geometry.strings8.", "geometry.strings16.", "geometry.strings23.", "geometry.strings24.")
        for name in ("music.", "effect.music.")
    ),
    *(
        (
            "H7029",
            "pact",
            prefix + "effect.advanced.template:native-diy:17",
            "differs",
            "Spin uses scene 510 rather than the historical DIY slot.",
        )
        for prefix in ("", "geometry.strings8.", "geometry.strings16.", "geometry.strings23.", "geometry.strings24.")
    ),
    *(
        (sku, label, f"={prefix}effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE)
        for sku, label, counts in (
            ("H7020", "pact", (1, 2)),
            ("H7025", "unidentified", ()),
            ("H7029", "pact", (8, 16, 23, 24)),
            ("H705A", "", ()),
            ("H70C2", "unidentified", ()),
        )
        for prefix in ("", *(f"geometry.strings{count}." for count in counts))
    ),
    ("H7025", "unidentified", "effect.single-layer.template:h7025:16", "refused", DIY_DESTINATION_FROM_ONE),
    ("H70C2", "unidentified", "effect.single-layer.template:paint", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        (
            "H705A",
            label,
            f"geometry.{suffix}.effect.single-layer.template:single:0:0",
            "refused",
            DIY_DESTINATION_FROM_ONE,
        )
        for label, suffixes in (
            ("", ("ic12", "ic35", "ic72", "ic108")),
            ("pact1.2", tuple(f"strings{count}" for count in range(1, 10))),
        )
        for suffix in suffixes
    ),
    ("H7029", "pact", "installation.configured_strings.", "refused", "The detail settings exclude bulb count changes."),
    ("H7029", "pact", "geometry.strings8.scene.dreamland", "differs", BULB_STOCK_GEOMETRY),
    ("H7029", "pact", "geometry.strings8.scene.nebula", "differs", BULB_STOCK_GEOMETRY),
    ("H7029", "pact", "geometry.strings16.scene.nebula", "differs", BULB_STOCK_GEOMETRY),
    ("H7029", "pact", "scene.dreamland", "extra", BULB_STOCK_GEOMETRY),
    ("H7029", "pact", "scene.nebula", "extra", BULB_STOCK_GEOMETRY),
    ("H7029", "pact", "scene.twilight", "extra", BULB_STOCK_GEOMETRY),
    *(
        ("H7020", "pact", f"={prefix}color_temp.below_min", "differs", "The reference permits 2000 K, not 2300 K.")
        for prefix in ("", "geometry.strings1.", "geometry.strings2.")
    ),
    ("H7020", "pact", "geometry.strings1.scene.nebula", "differs", BULB_STOCK_GEOMETRY),
    ("H7020", "pact", "scene.dreamland", "extra", BULB_STOCK_GEOMETRY),
    ("H7020", "pact", "scene.nebula", "extra", BULB_STOCK_GEOMETRY),
    ("H7020", "pact", "scene.twilight", "extra", BULB_STOCK_GEOMETRY),
    *(
        (
            "H705A",
            label,
            f"{prefix}{request}",
            "differs",
            reason,
        )
        for request, reason in (
            (
                "effect.advanced.template:native-diy:17",
                "The editor applies seven colours to every Spin layer; master retained the raw seed palettes.",
            ),
            ("color_temp.", "The reference uses white direct RGB for whole-light Kelvin; master used black."),
            ("segment.color_temp.", "The reference keeps white direct RGB for masked Kelvin; master used black."),
        )
        for label in ("pact1.1", "pact1.2", "unidentified")
        for prefix in (
            "",
            *(f"geometry.ic{count}." for count in (12, 35, 72, 108)),
            *(f"geometry.strings{count}." for count in range(1, 10) if label == "pact1.2"),
        )
    ),
    ("H7020", "pact", "effect.advanced.template:native-diy:17", "differs", H7020_SAVED_SPIN),
    ("H7020", "pact", "geometry.strings1.effect.advanced.template:native-diy:17", "differs", H7020_SAVED_SPIN),
    ("H7020", "pact", "geometry.strings2.effect.advanced.template:native-diy:17", "differs", H7020_SAVED_SPIN),
    ("H1A42", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    *(
        ("H1A42", "unidentified", prefix + name, kind, reason)
        for prefix in ("", "geometry.ic1.", "geometry.ic3.", "geometry.ic4.", "geometry.ic5.")
        for name, kind, reason in (
            ("scene.fire", "differs", CATALOGUE_SCENE_SPEED),
            ("scene.forest", "differs", CATALOGUE_SCENE_SPEED),
            ("effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
            ("effect.single-layer.template:paint", "refused", "The editor allocates destinations 1..240, not zero."),
            (
                "effect.single-layer.template:single:0:0",
                "refused",
                "The editor allocates destinations 1..240, not zero.",
            ),
        )
    ),
    *(
        (
            "H1A42",
            "unidentified",
            name,
            "differs",
            "The RGBIC screen scales companion parameters to the installed IC count rather than fixed defaults.",
        )
        for name in ("geometry.ic4.music.piano_keys", "geometry.ic5.music.piano_keys")
    ),
    ("H1A43", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H1A43", "unidentified", "geometry.ic1.color_temp.", "differs", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.rgb.", "differs", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.brightness.all.", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.brightness.half.", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.all", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.half", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.two_groups", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color_temp.all", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color_temp.half", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.scene.fire", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "geometry.ic1.scene.forest", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "scene.fire", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "scene.forest", "differs", CATALOGUE_SCENE_SPEED),
    *(
        (sku, label, f"={prefix}effect.single-layer.template:{template}", "refused", DIY_DESTINATION_FROM_ONE)
        for sku, label, counts in (
            ("H1AB2", "unidentified", (1, 9, 21)),
            ("H612A", "pact", (1,)),
            ("H61E5", "pact", (1, 30)),
            ("H61F5", "", (21, 80, 81, 100, 101)),
        )
        for prefix in ("", *(f"geometry.ic{count}." for count in counts))
        for template in ("paint", "single:0:0")
    ),
    ("H1AB2", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H1AB2", "unidentified", "geometry.ic1.scene.aurora", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic1.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic1.scene.glacier", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic9.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic9.scene.glacier", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic21.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H600A", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H601C", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6020", "unidentified", "color_temp.below_min", "differs", H6020_LIVE_KELVIN_RANGE),
    ("H6020", "unidentified", "color_temp.min", "differs", H6020_LIVE_KELVIN_RANGE),
    ("H607C", "pact", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    *(
        (
            "H607C",
            "pact",
            name,
            "refused",
            "The single and paired editors use the saved destination or allocate 1 through 240, "
            "not master's conversion of zero to 254.",
        )
        for name in ("effect.single-layer.template:native:106:89", "effect.multi-layer.template:native:paired")
    ),
    (
        "H607C",
        "pact",
        "music.paired",
        "differs",
        "Paired Hopping uses no-colour 01 01 01 and the base Rhythm preset uses 00 00 00, "
        "not master's black background and whole-lamp Rhythm preset.",
    ),
    (
        "H607C",
        "pact",
        "effect.single-layer.template:paint",
        "differs",
        "Master substituted 900. The separate sketch controller activates 800 after uploading Paint.",
    ),
    (
        "H607C",
        "pact",
        "music.hopping",
        "differs",
        "The reference initialises Hopping with the no-colour value 01 01 01, not master's black 00 00 00.",
    ),
    *(
        (
            "H607C",
            "unidentified",
            key,
            "extra",
            "Master required a protocol ID. The reference selects type 209 by SKU and uses the same "
            "section, colour, scene, music and settings controllers without testing that ID.",
        )
        for key in (
            "boolean.base_enabled.",
            "boolean.gradual.",
            "boolean.pole_enabled.",
            "color_temp.",
            "dreamview.same_brightness",
            "dreamview.switch_group",
            "effect.music.template:music:touching",
            "effect.single-layer.template:paint",
            "music.fantasy",
            "music.fusion",
            "music.hopping",
            "music.luminous",
            "music.paired",
            "music.rhythm",
            "music.splash",
            "music.spring",
            "music.stippling",
            "music.touching",
            "power_on_behaviour.query",
            "query.colour_mode",
            "query.segments.",
            "rgb.",
            "scene.",
            "segment.brightness.",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        )
    ),
    ("H6076", "pact1.1", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H6076", "fw1.02.00", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H6076", "pact2.1", "query.colour_mode", "differs", H6076_COMBINED_STATUS),
    ("H6076", "pact2.1", "query.brightness", "refused", H6076_COMBINED_STATUS),
    ("H6076", "pact2.1", "query.segments.", "differs", H6076_COMBINED_STATUS),
    ("H6076", "pact2.1", "boolean.gradual.query", "differs", H6076_COMBINED_STATUS),
    ("H6076", "", "effect.single-layer.template:paint", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6076", "", "effect.single-layer.template:single:0:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6072", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    *(
        ("H6072", label, "color_temp.", "differs", "Legacy whole white sends ff 00, not the RGB mask 00 ff.")
        for label in (
            "=fw1.00.10-hw1.00.01",
            "=fw1.00.11-hw1.00.00",
            "=fw1.01.00-hw0.00.00",
            "=pact1.1-fw1.03.00-hw0.00.00",
        )
    ),
    ("H6072", "", "effect.single-layer.template:single:0:1", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H6072", label, "effect.single-layer.template:paint", "refused", DIY_DESTINATION_FROM_ONE)
        for label in (
            "fw1.00.11-hw1.00.01",
            "fw1.00.99",
            "fw1.01.00-hw1.00.01",
            "fw1.03.00",
            "pact1.1-fw1.02.99",
            "pact1.1-fw1.03.00-hw1.00.01",
            "pact2.1-fw2.",
        )
    ),
    ("H6076", "fw1.02.00", "color_temp.below_min", "differs", H6076_KELVIN_WITHOUT_PROTOCOL_ID),
    ("H1771", "unidentified", "effect.single-layer.template:h1771:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B2", "unidentified", "effect.single-layer.template:native-diy:fade", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60A1", "", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H60B0", "", f"=query.{version}", "refused", "the reference reads both BLE versions in the combined reply")
        for version in ("firmware", "hardware")
    ),
    ("H60B0", "pact1.1", "effect.advanced.template:h60b0:1:1:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.2", "effect.advanced.template:h60b0:1:1:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.1", "effect.single-layer.template:h60b0:1:single:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.2", "effect.single-layer.template:h60b0:1:single:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.3", "effect.advanced.template:h60b0:3:0:2", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.3", "effect.multi-layer.template:h60b0:3:1:2", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60A1", "", "query.bulk_status", "refused", H60A1_STANDARD_MODE_QUERY),
    (
        "H60A1",
        "",
        "query.brightness",
        "extra",
        "master refused the standalone AA04 panel brightness read used by the reference on connection",
    ),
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
    *(
        (
            "H6199",
            label,
            f"=scene.{name}",
            "differs",
            "master used sharing selectors 199 and 401; the reference starts catalogue entries by their own code",
        )
        for label in (
            "pact1-telink-fw1.6.1",
            "pact1.1-fw1.07.02-hw3.02.01",
            "pact1.1-fw1.10.04-hw3.03.99",
            "pact1.1-fw1.10.04-hw3.05.00",
        )
        for name in ("awaken c", "dracarys", "green reign", "halloween-a")
    ),
    ("H1771", "", "scene.tranquility", "differs", SLEEP_SCENE_UPLOAD),
    *(
        (sku, "", f"{prefix}{name}", "differs", ENERGETIC_BODY)
        for sku, prefixes in (("H6099", ("", *_LIGHT_COUNTS)), ("H70C2", ("",)))
        for prefix in prefixes
        for name in ("music.energetic", "effect.music.template:music:energetic")
    ),
    *(
        (
            "H61E5",
            "pact",
            name,
            "differs",
            "the reference scales these defaults to 36 lights; master did not",
        )
        for name in (
            "music.day_and_night",
            "music.piano_keys",
            "geometry.ic1.music.day_and_night",
            "geometry.ic30.music.day_and_night",
            "geometry.ic30.music.piano_keys",
        )
    ),
    *(
        ("H7020", "pact", f"{prefix}{name}", "differs", "the reference sends 0 for dynamic rhythm; master sent 1")
        for prefix in ("", "geometry.strings1.", "geometry.strings2.")
        for name in ("music.rhythm", "effect.music.template:music:rhythm")
    ),
    *(
        ("H60A6", "", name, "differs", CATALOGUE_MARKER)
        for name in (
            "scene.night",
            "scene.sunrise",
            "effect.advanced.template:native:",
            "effect.single-layer.template:native:",
        )
    ),
    *(
        (
            "H6199",
            label,
            "music.rhythm",
            "differs",
            "the reference sends 1 for dynamic rhythm on protocol 1/1 and 0 on later ones; master sent 0 on all",
        )
        for label in ("pact1-telink", "pact1.1-")
    ),
    ("H6199", "pact1-telink-fw1.6.1", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.07.02-hw3.02.01", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.03.99", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    ("H6199", "pact1.1-fw1.10.04-hw3.05.00", "video.mode.part_sound_sat50", "extra", PACT_1_1_NO_SOUND),
    *(
        (
            "H6199",
            f"pact{protocol}",
            "=effect.music.template:music:energetic",
            "differs",
            "The onboard selector defaults to the reference maximum of 99, not 100. Unlisted 5/1 uses 4/1.",
        )
        for protocol in (2, 3, 4, 5)
    ),
    *(
        (
            "H6199",
            f"={label}",
            f"=video.mode.{mode}",
            "refused",
            "master set softness to 100 even with sound off; this controller lacks the sound and softness control",
        )
        for label in (
            "pact1-telink-fw1.6.0",
            "pact1.1-fw1.07.01-hw3.02.01",
            "pact1.1-fw1.10.04-hw3.04.00-wifi-fw1.00.33-hw1.03.00",
            "pact2-fw1.5",
            "pact2.1-fw1.06.00-hw1.00.05",
            "pact2.1-fw1.07.01-hw3.02.01",
            "pact2.1-fw1.10.04-hw3.04.00-wifi-fw1.00.33-hw1.03.00",
            "pact2.1-fw1.10.04-hw4.00.00-wifi-fw1.00.33-hw1.03.00",
        )
        for mode in ("game", "movie")
    ),
    *(
        (
            "H6199",
            f"={label}",
            "=video.relative_brightness",
            "refused",
            RETAINED_EDGE_PAIR,
        )
        for label in (
            "pact2-frk-fw1.10.4",
            "pact2.1-fw1.10.02-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.01-wifi-fw1.00.30-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.10-wifi-fw1.00.33-hw1.03.00",
            *(f"pact{protocol}.1-fw1.10.04-hw3.02.01-wifi-fw1.00.33-hw1.03.00" for protocol in (3, 4, 5)),
        )
    ),
    ("H6199", "pact5.1-", "dreamview.", "extra", UNLISTED_DREAMVIEW),
    ("H618A", "pact3-hw3", "query.segments.5", "extra", SEGMENT_PAGE_LIMIT),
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
    *(
        (sku, label, f"{prefix}effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES)
        for sku, label, prefixes in (
            ("H612A", "pact", ("", "geometry.ic1.")),
            ("H61E5", "pact", ("", "geometry.ic1.", "geometry.ic30.")),
        )
        for prefix in prefixes
    ),
    *(
        (sku, "unidentified", f"={prefix}effect.music.template:music:energetic", "extra", UNLISTED_PROTOCOL)
        for sku, prefixes in (("H61E5", ("", "geometry.ic1.", "geometry.ic30.")),)
        for prefix in prefixes
    ),
    ("H612A", "unidentified", "boolean.gradual.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.rgb.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.scene.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H612A", "unidentified", "geometry.ic1.segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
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
    ("H61F5", "", "effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "geometry.ic21.effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "geometry.ic80.effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "geometry.ic81.effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "geometry.ic100.effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "geometry.ic101.effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
    ("H61F5", "", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H61F5", "", "geometry.ic101.color_temp.", "differs", H61F5_SECTIONS),
    ("H61F5", "", "geometry.ic101.rgb.", "differs", H61F5_SECTIONS),
    ("H61F5", "", "geometry.ic101.segment.color.out_of_range", "extra", H61F5_SECTIONS),
    ("H61E5", "pact", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H61E5", "pact", "scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic30.scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.forest", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.sports", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "pact", "geometry.ic1.scene.universe", "differs", SCENE_AS_CATALOGUED),
    ("H61E5", "unidentified", "boolean.gradual.", "extra", UNLISTED_PROTOCOL),
    *(
        (
            "H61E5",
            "pact",
            f"{prefix}color_temp.",
            "differs",
            "The reference writes black direct RGB for whole-strip Kelvin; master wrote white.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.")
    ),
    ("H61E5", "unidentified", "color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.color_temp.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.music.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.query.segments.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.rgb.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.scene.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.brightness.", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.all", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.first", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.half", "extra", UNLISTED_PROTOCOL),
    ("H61E5", "unidentified", "geometry.ic1.segment.color.two_groups", "extra", UNLISTED_PROTOCOL),
    ("H70C2", "unidentified", "query.segments.4", "refused", H70C2_SECTIONS),
    ("H70C2", "unidentified", "query.segments.5", "refused", H70C2_SECTIONS),
    ("H70C2", "unidentified", "rgb.", "differs", H70C2_SECTIONS),
    ("H70C2", "unidentified", "segment.brightness.all.", "refused", H70C2_SECTIONS),
    ("H70C2", "unidentified", "segment.color.all", "refused", H70C2_SECTIONS),
    ("H70C2", "unidentified", "segment.color.two_groups", "refused", H70C2_SECTIONS),
    ("H70C2", "unidentified", "music.fountain", "differs", H70C2_MUSIC),
    ("H70C2", "unidentified", "music.hopping", "differs", H70C2_MUSIC),
    ("H70C2", "unidentified", "music.separation", "differs", H70C2_MUSIC),
    ("H70C2", "unidentified", "music.shiny", "differs", H70C2_MUSIC),
    ("H61E5", "unidentified", "geometry.ic30.color_temp.", "extra", UNLISTED_PROTOCOL),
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
    ("H618A", "", "scene.mother's day", "differs", SCENE_AS_CATALOGUED),
    ("H617E", "fw1.0", "scene.dreamland-b", "differs", SCENE_AS_CATALOGUED),
    *(
        (sku, label, f"=query.segments.{page}", "extra" if page == last else "differs", SECTIONS_WITH_LEVELS)
        for sku, last, labels in (
            ("H618A", 5, ("fw1.06.00-hw1.00.01", "legacy", "pact3.1-fw1.05.00-hw2.99.99")),
            ("H619A", 4, ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01")),
        )
        for label in labels
        for page in range(1, last + 1)
    ),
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

# The names were not recorded. Where these complete pairs are used as the controller input, the reference refuses them
# at admission, before firmware, hardware or any of the historical commands matter.
REFUSED_IDENTITIES = {
    **{
        ("H6181", label): "Only 10/1 and 10/2 can select the advertised controller."
        for label in (
            "pact1.1",
            "pact1.1-fw1.03.00-hw1.00.03",
            "pact1.1-fw1.03.00-hw1.00.04",
            "pact1.1-fw1.03.01-hw1.00.03",
            "pact10.3-fw2.04.00-hw2.01.00",
        )
    },
    **{
        ("H6182", label): "Only 2/1 can select the advertised controller."
        for label in (
            "pact1.1",
            "pact1.1-hw0.99.99",
            "pact1.1-hw1.00.00",
            "pact1.1-hw1.99.99",
            "pact1.1-hw2.00.00",
            "pact1.1-hw2.01.00",
            "pact2.2-fw1.02.99-hw2.01.00",
        )
    },
}

# Identities the rules cannot resolve on purpose: master decides them without a value the rebuild waits for.
NOT_READY_PINNED = {
    **{
        ("H6182", label): "The recorded identity lacks firmware or hardware required by the controller rules."
        for label in (
            "original-controller-name",
            "pact2.1",
            "pact2.1-hw1.00.00",
            "pact2.1-hw2.01.00",
            "unidentified",
        )
    },
    **{
        ("H6181", label): "the controller and scene rules require firmware and hardware before replay"
        for label in ("original-controller-name", "pact10.1", "unidentified")
    },
    ("H605C", "pact1.1"): "capture and brightness require firmware, absent from this pair-only record",
    ("H605C", "pact1.2"): "setup and calibration only; detail admission rejects this pair, and firmware is absent",
    ("H605C", "unidentified"): "detail admission requires a listed protocol ID and setup needs firmware",
    ("H6072", "fw1.01.00"): "segment layout and Paint require the missing hardware version",
    ("H6072", "pact1.1-fw1.03.00"): "protocol ID selects music but cannot replace hardware for the segment layout",
    ("H6072", "unidentified"): "both firmware and hardware are required for the segment layout",
    ("H6159", "original-controller-name"): "the original name supplies neither controller firmware nor hardware",
    ("H6159", "pact1.1"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6159", "pact2.1"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6159", "unidentified"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6138", "original-controller-name"): "its music selector requires firmware, absent from this name-only record",
    ("H6138", "pact1.1"): "the unlisted fallback needs versions, absent from this pair-only record",
    ("H6138", "pact10.1"): "the later music modes require versions, absent from this pair-only record",
    ("H6138", "unidentified"): "its music selector needs firmware, absent from this unidentified record",
    ("H6139", "original-controller-name"): "its rules read firmware, which this recorded identity does not supply",
    ("H6139", "pact1.1"): "its rules read firmware, which this recorded identity does not supply",
    ("H6139", "pact10.1"): "its music rule reads firmware and hardware, which this recorded identity does not supply",
    ("H6139", "unidentified"): "its rules read firmware, which an unidentified lamp has not reported",
    ("H6179", "pact10.1"): "its upload and music rules read firmware and hardware, which this record lacks",
    ("H6179", "unidentified"): "both naming routes require an advertised protocol ID, which this record lacks",
    ("H6053", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6053", "pact1.1-fw1.00.12"): "its section rule requires hardware; this recorded identity supplies none",
    ("H6053", "pact2.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6053", "pact3.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6053", "unidentified"): "setup requires firmware and hardware; this recorded identity supplies neither",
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
    (
        "H6102",
        "configured-firmware-hardware-pact1.1-fw1.6.0-hw1.00.03",
    ): "malformed configured firmware is not a version",
    ("H6102", "pact1.1"): "the controller requires versions absent from the record",
    ("H6102", "pact10.1"): "the controller requires versions absent from the record",
    ("H6102", "unidentified"): "neither version is recorded",
    ("H6117", "pact1.1"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6117", "pact2.1"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6117", "unidentified"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6125", "pact1.1"): "firmware and hardware are missing",
    ("H6125", "pact10.1"): "firmware and hardware are missing",
    ("H6125", "unidentified"): "firmware and hardware are missing",
    ("H6127", "pact1.1"): "firmware and hardware are missing",
    ("H6127", "pact10.1"): "firmware and hardware are missing",
    ("H6127", "unidentified"): "firmware and hardware are missing",
    ("H617A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617C", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617E", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H617F", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H618A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
    ("H6199", "no-pact"): "setup waits for its firmware and hardware, neither of them reported",
    ("H619A", "unidentified"): "its rules read firmware and hardware, which an unidentified lamp has not reported",
}
