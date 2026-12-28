"""Known failures for H6125."""

from .reasons import (
    CATALOGUE_FORMAT_ONE,
    DIY_DESTINATION_FROM_ONE,
    H6102_RGB_MUSIC,
    H6102_SCENES,
    H6127_FULL,
    H6127_OUTSIDE_MUSIC_BANDS,
    H6127_UNLISTED,
    NORMAL_TEMPLATES,
    Failure,
)

H6125_FW_1_03_00 = ("pact1.1-fw1.03.00", "pact1.2-fw1.03.00")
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
H6125_REGISTER = (*H6125_FW_1_03_00, *H6125_LOCAL, *H6125_FORMAT_ZERO, *H6125_EXTENDED)
H6125_REFERENCE_DIFFERENCES = (
    (H6125_FORMAT_ZERO, ("scene.awaken c", "scene.green reign"), "refused", CATALOGUE_FORMAT_ONE),
    (
        H6125_FW_1_03_00,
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
        (*H6125_FW_1_03_00, *H6125_LOCAL, *H6125_FORMAT_ZERO),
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
FAILURES: tuple[Failure, ...] = (
    *(
        ("H6125", label, name, kind, reason)
        for labels, names, kind, reason in H6125_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
)
