"""Known failures for H612A and H617A to H61F5."""

from .reasons import (
    BLANK_SCREEN_UNREAD_SAME_TONE,
    DIY_DESTINATION_FROM_ONE,
    LIVE_SCREEN_COLOUR_MODE_SELECTOR,
    NORMAL_TEMPLATES,
    RETAINED_EDGE_PAIR,
    SCENE_AS_CATALOGUED,
    UNLISTED_PROTOCOL,
    Failure,
)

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
SCENE_FORMAT_AT_HARDWARE_1_00_03 = (
    "master offered scene format 1 from hardware 1.00.02; for this product type the reference needs 1.00.03, and the "
    "rebuild follows it (decided 2026-12-07)"
)
SCENE_FORMAT_REQUIRES_QUALIFIED_VERSIONS = (
    "master converted format-1 scenes below firmware 1.06.00 or hardware 1.00.02 through an unreachable path; the "
    "live reference screen withholds format 1 there, and the rebuild follows it"
)
SECTIONS_WITH_LEVELS = (
    "master read section pages colour only, four per page, from an unrouted screen; the live reference screen "
    "reads brightness and colour three per page on every identity, and the rebuild follows it (decided 2026-12-07)"
)
H61F5_SECTIONS = (
    "The reference rounds installed ICs up in groups of five.  Master capped 101 ICs at 20 instead of 21 segments."
)
DAY_AND_NIGHT_MIN_PIECE = "master refused day_and_night at one light; the reference sends a piece count of zero"
ZERO_COUNT_AT_FEW_LIGHTS = (
    "The reference sends zero pieces or keys where the light count rounds down to none; master sent one."
)
SECTION_NAMED_TWICE = (
    "Master sent a colour for a section that a later group names again; the reference keeps one colour for each "
    "section, so only the later one is sent."
)
LISTED_PROTOCOL_ONLY = "The reference offers music and DIY only to a lamp reporting its listed protocol."
FAILURES: tuple[Failure, ...] = (
    *(
        (sku, "pact", "=geometry.ic1.segment.color.two_groups", "differs", SECTION_NAMED_TWICE)
        for sku in ("H612A", "H61E5")
    ),
    *(
        (
            "H6199",
            f"={label}",
            "=effect.video.template:video:movie",
            "extra",
            "Master started on the full screen; the reference starts on part of it.",
        )
        for label in (
            "pact2-frk-fw1.10.4",
            "pact2.1-fw1.10.02-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.01-wifi-fw1.00.30-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.10-wifi-fw1.00.33-hw1.03.00",
            "pact3.1-fw1.10.04-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
            "pact4.1-fw1.10.04-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
        )
    ),
    *(
        (
            "H6199",
            f"pact{protocol}",
            f"=music.{mode}",
            "differs",
            "Master started music in the dynamic style; the reference starts every effect with style 1, calm here.",
        )
        for protocol in (2, 3, 4)
        for mode in ("energetic", "energetic.sensitivity_50", "rhythm", "rolling", "spectrum")
    ),
    *(
        (
            "H6199",
            "pact1",
            f"={name}",
            "differs",
            "Master sent a picked colour with no temperature; the reference sends the matching white's, else 2000 K.",
        )
        for name in (
            "rgb.123456",
            "rgb.black",
            "rgb.red",
            "rgb.white",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        )
    ),
    *(
        (sku, label, prefix, "refused", LISTED_PROTOCOL_ONLY)
        for sku, labels in {
            **dict.fromkeys(("H617A", "H617C", "H617E", "H617F", "H619A"), ("fw",)),
            "H618A": ("fw",),
        }.items()
        for label in labels
        for prefix in ("music.", "effect.music.", "effect.advanced.template:native-diy:501")
    ),
    *(
        ("H618A", label, "effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES)
        for label in ("pact3-hw3", "pact3.1-")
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
            "H618A": (
                "fw1.05.00-hw1.00.01",
                "fw1.06.00-hw1.00.01",
                "fw1.06.00-hw1.00.02",
                "pact3-hw3",
                "pact3.1-fw1.05.00-hw2.99.99",
            ),
            "H619A": ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01", "fw1.06.00-hw1.00.02"),
        }.items()
        for label in labels
        for template in ("paint", "single:0:0")
    ),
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
        (
            "H61E5",
            "pact",
            f"={prefix}{name}",
            "differs",
            "The reference uploads Energetic's palette and fixed colour first; master sent the selector alone.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.")
        for name in ("music.energetic", "music.energetic.sensitivity_50", "effect.music.template:music:energetic")
    ),
    *(
        (
            "H61E5",
            "pact",
            f"={prefix}scene.sports",
            "differs",
            "The reference applies Sports' default catalogue speed, 255, on every send; master sent the embedded 252.",
        )
        for prefix in ("", "geometry.ic30.")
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
    ("H612A", "pact", "geometry.ic1.music.fountain", "differs", ZERO_COUNT_AT_FEW_LIGHTS),
    ("H612A", "pact", "geometry.ic1.music.piano_keys", "differs", ZERO_COUNT_AT_FEW_LIGHTS),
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
            ("H618A", 5, ("fw1.05.00-hw1.00.01", "fw1.06.00-hw1.00.01", "pact3.1-fw1.05.00-hw2.99.99")),
            ("H619A", 4, ("fw1.05.99-hw1.00.02", "fw1.06.00-hw1.00.01")),
        )
        for label in labels
        for page in range(1, last + 1)
    ),
    *(
        ("H6199", label, "=video.blank_screen.on", "differs", BLANK_SCREEN_UNREAD_SAME_TONE)
        for label in (
            "pact2-frk-fw1.10.4",
            "pact2.1-fw1.10.02-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.01-wifi-fw1.00.30-hw1.03.00",
            "pact2.1-fw1.10.04-hw3.02.10-wifi-fw1.00.33-hw1.03.00",
            "pact3.1-fw1.10.04-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
            "pact4.1-fw1.10.04-hw3.02.01-wifi-fw1.00.33-hw1.03.00",
        )
    ),
    (
        "H61E5",
        "pact",
        "=geometry.ic1.music.fountain",
        "differs",
        "a one-light strip is too short for a piece, so the reference starts Fountain with none",
    ),
)
