"""Known failures for H6102."""

from .reasons import (
    CATALOGUE_FORMAT_ONE,
    DIY_DESTINATION_FROM_ONE,
    H6102_RGB_MUSIC,
    H6102_SCENES,
    NORMAL_TEMPLATES,
    Failure,
)

H6102_CONFIGURED_PROTOCOL_1 = (
    "configured-firmware-hardware-pact1.1-fw1.06.",
    "configured-firmware-hardware-pact1.2-",
    "configured-firmware-pact1.",
)
H6102_CONFIGURED_LATER = (
    "configured-firmware-hardware-pact10.",
    "configured-firmware-pact10.",
    "configured-hardware-pact10.",
)
H6102_CONFIGURED = (*H6102_CONFIGURED_PROTOCOL_1, *H6102_CONFIGURED_LATER)
H6102_UNLISTED = ("pact1.1-fw2.", "pact10.3-")
H6102_LATER = ("pact10.1-", "pact10.2-")
H6102_BELOW_1_03_01 = ("pact1.1-fw1.01.20", "pact1.1-fw1.03.00", "pact1.2-fw1.03.00")
H6102_SECTIONED = ("pact1.1-fw1.03.01", "pact1.1-fw1.03.99", "pact1.1-fw1.04.", "pact1.1-fw1.05.")
H6102_EXTENDED = ("pact1.1-fw1.06.00-hw1.00.03", "pact1.1-fw1.06.99", "pact1.1-fw1.07.00-hw1.00.03")
H6102_MASKED = ("pact1.1-fw1.06.00-hw1.00.02", "pact1.1-fw1.07.00-hw1.00.00")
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
        (*H6102_BELOW_1_03_01, *H6102_SECTIONED, *H6102_EXTENDED, *H6102_MASKED, *H6102_LATER, *H6102_CONFIGURED),
        ("effect.single-layer.template:single:0:0",),
        "refused",
        "master supplied slot zero; the normal editor allocates DIY destinations 1 through 240",
    ),
    (
        ("pact1.2-fw1.03.00",),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        "master offered preset 501 on code 2 before the remap; the editor below 1.03.01 has only palette effects",
    ),
    (
        (*H6102_CONFIGURED, *H6102_EXTENDED, *H6102_LATER),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        (*H6102_SECTIONED, *H6102_EXTENDED, *H6102_MASKED, *H6102_CONFIGURED_PROTOCOL_1, *H6102_UNLISTED),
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
        H6102_BELOW_1_03_01,
        ("boolean.limit.",),
        "extra",
        "the screen below 1.03.01 offers current limiting from firmware 1.01.20 on hardware 1.00.02 or later",
    ),
    (
        (
            *(
                f"pact10.{code}-fw{versions}"
                for code in (1, 2)
                for versions in ("2.03.", "2.04.00-hw1.00.02", "2.04.00-hw2.", "3.", "4.")
            ),
            "configured-firmware-pact10.",
        ),
        ("boolean.limit.",),
        "refused",
        "master offered current limiting on the remapped screen; only the screen below 1.03.01 offers it",
    ),
    (
        (*H6102_CONFIGURED_PROTOCOL_1, *H6102_EXTENDED, *H6102_UNLISTED),
        ("query.segments.5", "segment.brightness."),
        "extra",
        "firmware 1.06.00 and hardware 1.00.03 enable brightness and three records per page even on protocol 1",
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
        ("pact1.1-fw1.01.19", *H6102_BELOW_1_03_01, *H6102_SECTIONED, *H6102_MASKED, *H6102_UNLISTED),
        ("color_temp.",),
        "extra",
        "temperature is available before the section-brightness gate via the flagged or masked colour controller",
    ),
    (
        H6102_BELOW_1_03_01,
        H6102_RGB_MUSIC,
        "differs",
        "before firmware 1.03.01 the screen sends colour 02 and music 01 with a retained byte, not 0B and 11",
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
FAILURES: tuple[Failure, ...] = (
    *(
        (
            "H6102",
            "=configured-firmware-hardware-pact1.1-fw1.6.0-hw1.00.03",
            name,
            "extra",
            "master refused a malformed configured firmware; the rebuild has no configured versions and reads them "
            "from the lamp",
        )
        for name in ("color_temp.", "=query.colour_mode", "=scene.sunrise", *H6102_RGB_MUSIC)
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
    *(
        ("H6102", label, name, kind, reason)
        for labels, names, kind, reason in H6102_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
)
