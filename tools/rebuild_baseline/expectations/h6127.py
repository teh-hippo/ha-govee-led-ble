"""Known failures for H6127."""

from .reasons import (
    DIY_DESTINATION_FROM_ONE,
    H6102_RGB_MUSIC,
    H6102_SCENES,
    H6127_FULL,
    H6127_OUTSIDE_MUSIC_BANDS,
    H6127_UNLISTED,
    NORMAL_TEMPLATES,
    SECTION_WHITE,
    Failure,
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
        (*H6127_NORMAL_MASKED, *H6127_EXTENDED, "pact1.2-fw1.03.01", *H6127_NORMAL_LATER, "pact10.2-", "pact10.3-"),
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
        (
            "fw1.01.16",
            "fw1.03.00",
            "fw1.03.01",
            "pact1.1-fw1.01.15",
            "pact1.1-fw1.01.16",
            "pact1.1-fw1.01.19",
            "pact1.1-fw1.01.20",
            "pact1.1-fw1.03.00",
            "pact1.2-fw1.03.00",
            *H6127_MASKED,
        ),
        ("effect.single-layer.template:paint",),
        "extra",
        "the device page's sketch tab starts Paint as number 800 on every firmware",
    ),
    (
        H6127_REMAP,
        ("brightness.1", "brightness.50", "query.colour_mode", "rgb.", "scene.sunrise"),
        "extra",
        "master limited these to power; firmware 1.03.01 selects the sectioned controller independently of music",
    ),
    (H6127_FULL, ("query.brightness",), "extra", "master limited reads to power; a listed ID reads brightness"),
    (
        H6127_FULL,
        tuple(name for name in H6102_RGB_MUSIC if name != "rgb."),
        "extra",
        "master limited these to power; a listed ID selects music from firmware 1.03.01",
    ),
    (
        H6127_FULL,
        ("query.segments.1", "query.segments.2", "query.segments.3", "query.segments.4"),
        "extra",
        "the remapped controller reads fifteen sections",
    ),
    (
        H6127_REMAP,
        (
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
        "the percent brightness register accepts zero percent",
    ),
    (
        ("fw1.03.01-hw1.00.03",),
        ("boolean.gradual.",),
        "extra",
        "a lamp without a protocol ID from 1.03.01 gets the goods type 17 colour page, which offers Gradual",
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
FAILURES: tuple[Failure, ...] = (
    *(
        (
            "H6127",
            "fw1.03.01-hw1.00.03",
            f"scene.{scene}",
            "extra",
            "without a protocol ID the settings screen takes every scene from the library below firmware 1.04 too",
        )
        for scene in ("awaken c", "dracarys", "green reign", "halloween-a")
    ),
    *(
        ("H6127", label, "segment.color_temp.", "refused", SECTION_WHITE)
        for label in (*H6127_EXTENDED, *H6127_NORMAL_LATER, "pact10.2-", "pact10.3-")
    ),
    *(
        ("H6127", label, name, kind, reason)
        for labels, names, kind, reason in H6127_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
)
