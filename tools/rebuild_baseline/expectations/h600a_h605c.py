"""Known failures for H600A to H605C."""

from .reasons import (
    BLANK_SCREEN_UNREAD_SAME_TONE,
    DIY_DESTINATION_FROM_ONE,
    H6046_NO_PROTOCOL,
    MUSIC_KEEPS_COLOUR,
    RETAINED_EDGE_PAIR,
    UNLISTED_PROTOCOL,
    Failure,
)

H6046_MODE_QUERY = "The H6046 connection status read requests colour mode with selector 1, not the historical 0."
H6046_BAR_KELVIN = (
    "master writes only the selected section; the reference expands a colour-temperature selection to every section "
    "of each selected bar"
)
H6020_LIVE_KELVIN_RANGE = (
    "master clamped colour temperature to 2200..6500 from an unrouted helper; the live reference screen clamps "
    "product type 210 to 2700..6500"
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
    "master withheld music without a protocol ID; the reference's music constructor selects the eight standard-coded "
    "modes when no registered ID matches, and the rebuild's identity policy accepts an advertisement without an ID"
)
H6053_SCENES_WITHOUT_PROTOCOL_ID = (
    "master withheld these uploaded scenes without a protocol ID; the reference grants scene formats by firmware "
    "1.01.00 independently of the ID, and the rebuild's identity policy accepts an advertisement without an ID"
)
_H6053_NO_ID = ("fw1.00.10-hw0.00.00", "fw1.00.12-hw1.00.00", "fw1.01.00-hw0.00.00")
FAILURES: tuple[Failure, ...] = (
    *(
        ("H605C", "pact1.1", f"={prefix}music.{mode}", "differs", MUSIC_KEEPS_COLOUR)
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
        for mode in ("rhythm", "rolling", "spectrum")
    ),
    ("H605C", "pact1.1-fw1.00.12-wifi-fw1.00.08-", "=video.relative_brightness", "refused", RETAINED_EDGE_PAIR),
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
            "H605C",
            "pact",
            f"={prefix}segment.brightness.first.{level}",
            "differs",
            "Master addressed section 1 alone (mask 01); the reference sets the first brightness side "
            "as sections 1 through 3 (mask 07), independent of physical light count.",
        )
        for prefix in ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
        for level in (1, 100)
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
    ("H600A", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H601C", "unidentified", "effect.single-layer.", "refused", DIY_DESTINATION_FROM_ONE),
    ("H6020", "unidentified", "color_temp.below_min", "differs", H6020_LIVE_KELVIN_RANGE),
    ("H6020", "unidentified", "color_temp.min", "differs", H6020_LIVE_KELVIN_RANGE),
    *(
        (
            "H605C",
            f"pact{pact}-fw{fw}-wifi-fw1.00.08-",
            "=video.blank_screen.on",
            "differs",
            BLANK_SCREEN_UNREAD_SAME_TONE,
        )
        for pact in ("1.1", "1.2")
        for fw in ("1.00.08", "1.00.09", "1.00.11", "1.00.12")
    ),
)
