"""Known failures for H6117."""

from .reasons import DIY_DESTINATION_FROM_ONE, SECTION_WHITE, Failure

H6117_OLD_SCREEN = (
    "master selected an RGBIC controller by protocol ID alone; the reference selects the old RGB screen below "
    "hardware 1.00.02, with music selector 01 and codes 0/3/1/2"
)
H6117_PROTOCOL_1_MUSIC = (
    "master reversed Spectrum and Rolling on the 1/1 RGBIC controller; the reference assigns them codes 18 and 19"
)
H6117_KELVIN = (
    "master withheld Kelvin on 1/1 and always used selector 15 on 2/1; the reference offers 2000..9000 K on both "
    "screens, choosing flagged 02, masked 0b or 15 from hardware and firmware, independently of protocol ID"
)
H6117_NORMAL_TEMPLATES = (
    "master offered generic layered template 501; the reached normal editor offers thirteen variants 20..32, "
    "started through scene 2002, not that template"
)
H6117_PAINT = (
    "master granted paint by protocol ID alone; the reached RGBIC screen requires hardware 1.00.02 before it is "
    "admitted, even on 2/1"
)
H6117_EXPANDED_MUSIC = (
    "master granted companion music at firmware 1.07 on hardware 1.00.00; the reference's 1/x RGBIC screen "
    "requires hardware 1.00.02 as well as firmware 1.07"
)
H6117_PROTOCOL_2_MUSIC = (
    "master offered the lamp's own music on 2/x and 3/1 without the uploaded effects; the reference's page there "
    "shows no music"
)
H6117_UNLISTED_CONTROLLER = (
    "master refused an unlisted protocol or hardware controller; the reference chooses its screen by hardware "
    "and the rebuild resolves an unlisted protocol to its newest listed controller"
)
H6117_COUNTED_UPLOAD_LABELS = (
    "pact1.1-fw1.02.02-hw1.00.01",
    "pact1.1-fw1.02.03-hw1.00.01",
    "pact1.1-fw1.03.17-hw1.00.01",
    "pact1.1-fw1.03.18-hw1.00.01",
    "pact1.1-fw1.03.18-hw1.00.02",
    "pact1.1-fw1.03.99-hw1.00.02",
    "pact1.1-fw1.04.00-hw1.00.02",
    "pact1.1-fw1.05.99-hw1.00.02",
    "pact1.1-fw1.06.00-hw1.00.01",
    "pact1.1-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.99-hw1.00.02",
    "pact1.1-fw1.07.00-hw1.00.00",
    "pact1.1-fw1.07.00-hw1.00.02",
)
H6117_UNLISTED_LABELS = (
    "pact0.1-fw1.06.00-hw1.00.02",
    "pact1.0-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.00-hw2.01.00",
    "pact1.1-fw2.04.00-hw1.00.00",
    "pact1.1-fw2.04.00-hw2.01.00",
    "pact2.1-fw4.01.00-hw4.00.00",
)
H6117_UNLISTED_SECTIONED_LABELS = (
    "pact0.1-fw1.06.00-hw1.00.02",
    "pact1.0-fw1.06.00-hw1.00.02",
    "pact1.1-fw1.06.00-hw2.01.00",
    "pact1.1-fw2.04.00-hw2.01.00",
    "pact2.1-fw4.01.00-hw4.00.00",
)
H6117_REFERENCE_DIFFERENCES = (
    (H6117_UNLISTED_LABELS, ("boolean.gradual.",), "extra", H6117_UNLISTED_CONTROLLER),
    (
        ("pact1.1-fw1.04.00-hw1.00.02", "pact1.1-fw1.05.99-hw1.00.02", "pact2.1-fw1.04.00-hw1.00.02"),
        ("scene.awaken c", "scene.green reign"),
        "refused",
        "format-1 scenes require firmware 1.06.00; format-0 uploads start at 1.04.00 on these boards",
    ),
    (
        (
            "pact1.1-fw1.02.02-hw1.00.01",
            "pact1.1-fw1.02.03-hw1.00.01",
            "pact1.1-fw1.03.17-hw1.00.01",
            "pact2.1-fw1.03.17-hw1.00.01",
        ),
        ("boolean.gradual.",),
        "refused",
        "the Colour screen requires hardware 1.00.02 or firmware 1.03.18 for gradual switching",
    ),
    (
        (*H6117_COUNTED_UPLOAD_LABELS, "pact2.1-fw1.", "pact2.1-fw2.", "pact2.1-fw3."),
        ("effect.single-layer.template:single:0:0",),
        "refused",
        "master supplied slot zero; the normal editor allocates DIY destinations 1 through 240",
    ),
    (
        (
            "pact1.1-fw1.02.02-hw1.00.01",
            "pact1.1-fw1.02.03-hw1.00.01",
            "pact1.1-fw1.03.17-hw1.00.01",
            "pact1.1-fw1.03.18-hw1.00.01",
            "pact1.1-fw1.06.00-hw1.00.01",
            "pact1.1-fw1.07.00-hw1.00.00",
            "pact2.1-fw1.03.17-hw1.00.01",
            "pact2.1-fw1.03.18-hw1.00.01",
        ),
        ("music.energetic", "music.rhythm", "music.rolling", "music.spectrum", "effect.music.template:music:energetic"),
        "differs",
        H6117_OLD_SCREEN,
    ),
    (
        (
            "pact1.1-fw1.03.18-hw1.00.02",
            "pact1.1-fw1.03.99-hw1.00.02",
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
        ),
        ("music.rolling", "music.spectrum"),
        "differs",
        H6117_PROTOCOL_1_MUSIC,
    ),
    (
        (
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.04.",
            "pact2.1-fw1.06.",
            "pact2.1-fw1.07.",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        ),
        ("effect.advanced.template:native-diy:501",),
        "refused",
        H6117_NORMAL_TEMPLATES,
    ),
    (
        (
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99-hw1.00.02",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.04.",
            "pact2.1-fw1.06.",
            "pact2.1-fw1.07.",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        ),
        ("effect.single-layer.template:paint",),
        "refused",
        DIY_DESTINATION_FROM_ONE,
    ),
    (
        ("pact2.1-fw1.03.17-hw1.00.01", "pact2.1-fw1.03.18-hw1.00.01"),
        ("effect.single-layer.template:paint",),
        "refused",
        H6117_PAINT,
    ),
    (
        ("pact1.1-fw1.07.00-hw1.00.00",),
        (
            "music.bloom",
            "music.day_and_night",
            "music.fountain",
            "music.hopping",
            "music.piano_keys",
            "music.separation",
            "music.shiny",
        ),
        "refused",
        H6117_EXPANDED_MUSIC,
    ),
    (
        ("pact1.1-fw1.02.02-hw1.00.01", "pact1.1-fw1.02.03-hw1.00.01", "pact1.1-fw1.03.17-hw1.00.01"),
        ("color_temp.",),
        "extra",
        H6117_KELVIN,
    ),
    (
        (
            *H6117_UNLISTED_LABELS,
            "pact1.1-fw1.03.18-hw1.00.01",
            "pact1.1-fw1.03.18-hw1.00.02",
            "pact1.1-fw1.03.99-hw1.00.02",
            "pact1.1-fw1.04.00-hw1.00.02",
            "pact1.1-fw1.05.99-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.01",
            "pact1.1-fw1.07.00-hw1.00.00",
        ),
        ("color_temp.",),
        "extra",
        H6117_KELVIN,
    ),
    (("pact2.1-fw1.03.17-hw1.00.01",), ("color_temp.",), "differs", H6117_KELVIN),
    (
        ("pact2.1-fw1.03.18-hw1.00.01", "pact2.1-fw1.04.00-hw1.00.02"),
        ("color_temp.",),
        "differs",
        H6117_KELVIN,
    ),
    (
        H6117_UNLISTED_LABELS,
        (
            "brightness.1",
            "brightness.50",
            "query.brightness",
            "query.colour_mode",
            "rgb.",
            "scene.sunrise",
            "segment.color.all",
            "segment.color.first",
            "segment.color.half",
            "segment.color.two_groups",
        ),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        tuple(label for label in H6117_UNLISTED_LABELS if label != "pact2.1-fw4.01.00-hw4.00.00"),
        ("effect.music.template:music:energetic", "music.energetic", "music.rhythm", "music.rolling", "music.spectrum"),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        (
            "pact2.1-fw1.04.00-hw1.00.02",
            "pact2.1-fw1.06.00-hw1.00.02",
            "pact2.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw2.03.99-hw2.01.00",
            "pact2.1-fw2.04.00-hw2.00.99",
            "pact2.1-fw2.04.00-hw2.02.00",
            "pact2.1-fw2.04.00-hw2.99.99",
            "pact2.1-fw3.00.99-hw3.00.00",
            "pact2.1-fw3.01.00-hw3.04.00",
            "pact2.1-fw3.01.00-hw3.04.99",
        ),
        ("effect.music.template:music:energetic", "music.energetic", "music.rhythm", "music.rolling", "music.spectrum"),
        "refused",
        H6117_PROTOCOL_2_MUSIC,
    ),
    (
        H6117_UNLISTED_SECTIONED_LABELS,
        (
            "scene.awaken c",
            "scene.dracarys",
            "scene.green reign",
            "scene.halloween-a",
            "segment.brightness.",
        ),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        ("pact2.1-fw4.01.00-hw4.00.00",),
        ("brightness.0",),
        "extra",
        H6117_UNLISTED_CONTROLLER,
    ),
    (
        ("pact1.1-fw2.04.00-hw2.01.00",),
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
        H6117_UNLISTED_CONTROLLER,
    ),
)
FAILURES: tuple[Failure, ...] = (
    *(
        (
            "H6117",
            f"pact1.1-fw{version}-hw1.00.02",
            f"scene.{scene}",
            "extra",
            "master listed only the plain scenes below firmware 1.04; from hardware 1.00.02 the screen takes every "
            "scene from the library, with no filter by format",
        )
        for version in ("1.03.18", "1.03.99")
        for scene in ("awaken c", "dracarys", "green reign", "halloween-a")
    ),
    *(
        ("H6117", label, "segment.color_temp.", "refused", SECTION_WHITE)
        for label in (
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.99",
            "pact1.1-fw1.07.00-hw1.00.02",
            "pact2.1-fw1.03.18",
            "pact2.1-fw1.04.00",
            "pact2.1-fw1.06.00",
            "pact2.1-fw1.07.00",
            "pact2.1-fw2.",
            "pact2.1-fw3.",
        )
    ),
    *(
        ("H6117", label, name, kind, reason)
        for labels, names, kind, reason in H6117_REFERENCE_DIFFERENCES
        for label in labels
        for name in names
    ),
)
