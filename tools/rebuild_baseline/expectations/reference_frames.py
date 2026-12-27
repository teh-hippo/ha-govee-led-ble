"""Records whose bytes follow the live reference rather than master."""

# Records whose bytes follow the live unified RGBIC reference screen rather than master's unrouted defaults.
_SELECT_MUSIC = "3301010000000000000000000000000000000033"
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
