"""Known failures for H6138, H6139, H6159, H6179, H6181 and H6182."""

from .reasons import DIY_DESTINATION_FROM_ONE, UNLISTED_PROTOCOL, Failure

H6179_LOCAL_SCENES = (
    "The reference's reachable local scene list contains only codes 4, 5, 7, 8, 9, 10 and 16; "
    "master's sampled catalogue scenes are not in that list."
)
H6139_ORIGINAL_CONTROLLER = (
    "Rebuild uses its no-ID controller when there is no qualified protocol ID; master "
    "refused a lamp without an ID unless its name or exact versions marked the original controller."
)
H6139_MUSIC_COMPANIONS = (
    "The reference names companion mode 0x31 shiny, not radiant, and defaults bloom and shiny to its seven-colour "
    "music palette, which the rebuild sends; master sent one red colour."
)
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
FAILURES: tuple[Failure, ...] = (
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
            "differs",
            "The original controller cannot upload catalogue scenes even on second-generation hardware; "
            "it selects each by its code alone.",
        )
        for name in ("scene.disco", "scene.dusk")
    ),
    *(
        (sku, label, name, "extra", "Without uploads this controller selects every catalogue scene by its code alone.")
        for sku, label in (("H6181", "pact10.1-fw1.02.99-hw2.01.00"), ("H6182", "pact2.1-fw1.02.99-hw2.01.00"))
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
    ("H6179", "", "scene.disco", "refused", H6179_LOCAL_SCENES),
    ("H6179", "", "scene.dusk", "refused", H6179_LOCAL_SCENES),
    ("H6179", "", "scene.sunrise", "refused", H6179_LOCAL_SCENES),
    ("H6179", "pact", "effect.single-layer.template:single:0:0", "refused", DIY_DESTINATION_FROM_ONE),
)
