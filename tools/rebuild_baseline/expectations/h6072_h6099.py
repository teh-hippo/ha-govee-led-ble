"""Known failures for H6072 to H6099."""

from .reasons import BLANK_SCREEN_UNREAD_SAME_TONE, DIY_DESTINATION_FROM_ONE, LIVE_SCREEN_COLOUR_MODE_SELECTOR, Failure

H6097_NO_PROTOCOL = (
    "Master withheld this operation without an advertised protocol ID; the reference selects the type 273 "
    "controller by product type, not protocol values."
)
H6076_KELVIN_WITHOUT_PROTOCOL_ID = (
    "master gave 2700..6500 K unless protocol ID was 1/1; the reference gives 2200..6500 K whenever protocol type is "
    "not 2, including when no protocol ID is advertised"
)
H6076_COMBINED_STATUS = (
    "master used standalone status queries on protocol 2/1; the reachable reference screen requests domains A5 and A3 "
    "together. Base records are parsed only if present, and hardware responses remain unverified"
)
FAILURES: tuple[Failure, ...] = (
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
    ("H6093", "", "color_temp.", "refused", "master exposed compatibility Kelvin without a native projector control"),
    ("H6093", "", "rgb.", "refused", "the reference offers no whole-lamp colour; colours come from scenes and DIY"),
    ("H6093", "", "effect.advanced.template:projector:", "refused", "projector layer authoring is not implemented"),
    ("H6093", "", "effect.single-layer.template:projector:", "refused", "projector layer authoring is not implemented"),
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
        ("H6072", label, "color_temp.", "differs", "Below 1.00.11, whole white sends ff 00, not the RGB mask 00 ff.")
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
    ("H6097", "pact", "=video.blank_screen.on", "differs", BLANK_SCREEN_UNREAD_SAME_TONE),
    ("H6099", "pact", "=video.blank_screen.on", "differs", BLANK_SCREEN_UNREAD_SAME_TONE),
)
