"""Known failures for H66A0 to H8604."""

from .reasons import DIY_DESTINATION_FROM_ONE, H6046_NO_PROTOCOL, MUSIC_KEEPS_COLOUR, RETAINED_EDGE_PAIR, Failure

H70C2_SECTIONS = (
    "master used 15 segments and five 3-record pages; the reachable H70C2 screen has 10 sections read four per page "
    "(4+4+2), which the rebuild follows"
)
H70C2_MUSIC = (
    "master's H70C2 records use stale defaults for the remaining companion modes; the reachable RGBIC screen scales "
    "Piano Keys and Day and Night to the 200 physical lights"
)
BULB_STOCK_GEOMETRY = (
    "The reference uploads catalogue layers without fitting them to the configured strings. "
    "Master refuses an unqualified count and refits layers at the qualified count."
)
H7020_SAVED_SPIN = "The reference starts saved Spin through scene 508; master starts it through the DIY slot."
HDMI_GATE = "Master transposed Wi-Fi firmware and hardware; only hardware 2.01.11 with firmware >=2.02.11 adds HDR."
FAILURES: tuple[Failure, ...] = (
    *(
        ("H8604", "pact", f"={prefix}music.{mode}", "differs", MUSIC_KEEPS_COLOUR)
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for mode in ("rhythm", "rolling", "spectrum")
    ),
    ("H8604", "pact", "=video.relative_brightness", "refused", RETAINED_EDGE_PAIR),
    *(
        (
            "H8604",
            "pact",
            f"{prefix}effect.video.template:video:movie",
            "extra",
            "Master started on the full screen at saturation 100; the reference starts on part of it at saturation 50.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
    ),
    *(
        (
            "H8604",
            "pact",
            f"={prefix}segment.brightness.first.{level}",
            "differs",
            "Master addressed section 1 alone (mask 01); the reference sets the first brightness side "
            "as sections 1 through 3 (mask 07), independent of physical light count.",
        )
        for prefix in ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")
        for level in (1, 100)
    ),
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
)
