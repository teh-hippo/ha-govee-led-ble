"""Known failures for H60A1 to H60B2."""

from .reasons import DIY_DESTINATION_FROM_ONE, UNLISTED_PROTOCOL, Failure

PRODUCT_TYPE_SETTINGS = (
    "master gave the panel/ring switches and power-on behaviour only to the owner-qualified H60A6; the reference "
    "gives them to the product type whatever the identity, and the rebuild follows it (decided 2026-12-07)"
)
H60A1_NO_TEMPERATURE = (
    "master offered a temperature control; the reference hides it on every H60A1 ID, and sends a temperature only "
    "for a white picked as a colour"
)
H60A1_STANDARD_MODE_QUERY = (
    "master sent a bulk AC03 status query from another model's path; the live reference screen for H60A1 uses "
    "standalone AA0501 colour-mode reads with no bulk status"
)
CATALOGUE_MARKER = (
    "master sent the catalogue's leading 50; the reference checks it, drops it and sends the rest.  An H60A6 owner "
    "saw paint drawn one byte early with it and correctly without it (#862)"
)
RIPPLE_SCENE_ONLY = (
    "master offered a ripple template that replayed a catalogue ripple scene at a chosen speed; the reference builds "
    "ripples only through its advanced design and plays catalogue ripples as scenes, and the rebuild follows it"
)
HOPPING_BASE = "The reference starts Hopping with base RGB 1,1,1; master sent black."
FAILURES: tuple[Failure, ...] = (
    ("H60B2", "unidentified", "music.hopping", "differs", HOPPING_BASE),
    ("H60B0", "", "music.hopping", "differs", HOPPING_BASE),
    (
        "H60B2",
        "unidentified",
        "scene.macaron colors",
        "differs",
        "The reference uploads the current stock body unchanged; master recorded a stale body for the same effect.",
    ),
    ("H60B2", "unidentified", "effect.single-layer.template:native-diy:fade", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60A1", "", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    *(
        ("H60B0", "", f"=query.{version}", "refused", "the reference reads both BLE versions in the combined reply")
        for version in ("firmware", "hardware")
    ),
    ("H60B0", "pact1.1", "effect.multi-layer.template:h60b0:combined", "refused", RIPPLE_SCENE_ONLY),
    ("H60B0", "pact1.2", "effect.multi-layer.template:h60b0:combined", "refused", RIPPLE_SCENE_ONLY),
    ("H60B0", "pact1.1", "effect.advanced.template:h60b0:1:1:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.2", "effect.advanced.template:h60b0:1:1:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.1", "effect.single-layer.template:h60b0:1:single:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.2", "effect.single-layer.template:h60b0:1:single:1", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.3", "effect.advanced.template:h60b0:3:0:2", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60B0", "pact1.3", "effect.multi-layer.template:h60b0:3:1:2", "refused", DIY_DESTINATION_FROM_ONE),
    ("H60A1", "", "color_temp.", "refused", H60A1_NO_TEMPERATURE),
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
        ("H60A6", "", name, "differs", CATALOGUE_MARKER)
        for name in (
            "scene.night",
            "scene.sunrise",
            "effect.advanced.template:native:",
            "effect.single-layer.template:native:",
        )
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
