"""Known failures from the soft style that the protocol ID editors start music in."""

from .reasons import Failure

SOFT_STYLE_PAGE = (
    "master started music in the dynamic style; this editor starts in the soft style and sends it in every mode"
)
SOFT_STYLE_RHYTHM = "master started Rhythm in the dynamic style; this editor starts in the soft style"

FAILURES: tuple[Failure, ...] = (
    *(
        ("H6102", f"={label}", f"={name}", "differs", SOFT_STYLE_RHYTHM)
        for label in (
            "configured-firmware-hardware-pact1.1-fw1.06.00-hw1.00.03",
            "configured-firmware-hardware-pact1.2-fw1.06.00-hw1.00.03",
            "configured-firmware-pact1.1-fw1.06.00-hw1.00.03",
            "pact1.1-fw1.03.01-hw1.00.03",
            "pact1.1-fw1.03.99-hw1.00.03",
            "pact1.1-fw1.04.00-hw1.00.03",
            "pact1.1-fw1.05.99-hw1.00.03",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.03",
            "pact1.1-fw1.06.99-hw1.00.03",
        )
        for name in ("music.rhythm",)
    ),
    *(
        ("H6102", f"={label}", f"={name}", "differs", SOFT_STYLE_PAGE)
        for label in (
            "pact10.1-fw2.03.99-hw2.01.00",
            "pact10.1-fw2.04.00-hw1.00.01",
            "pact10.1-fw2.04.00-hw1.00.02",
            "pact10.1-fw2.04.00-hw2.00.99",
            "pact10.1-fw2.04.00-hw2.02.00",
            "pact10.1-fw2.04.00-hw2.99.99",
            "pact10.1-fw3.00.99-hw3.00.00",
            "pact10.1-fw3.01.00-hw3.04.00",
            "pact10.1-fw3.01.00-hw3.04.99",
            "pact10.1-fw4.01.00-hw4.00.00",
            "pact10.2-fw2.03.99-hw2.01.00",
            "pact10.2-fw2.04.00-hw1.00.01",
            "pact10.2-fw2.04.00-hw1.00.02",
            "pact10.2-fw2.04.00-hw2.00.99",
            "pact10.2-fw2.04.00-hw2.02.00",
            "pact10.2-fw2.04.00-hw2.99.99",
            "pact10.2-fw3.00.99-hw3.00.00",
            "pact10.2-fw3.01.00-hw3.04.00",
            "pact10.2-fw3.01.00-hw3.04.99",
            "pact10.2-fw4.01.00-hw4.00.00",
        )
        for name in (
            "effect.music.template:music:energetic",
            "music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.rolling",
            "music.spectrum",
        )
    ),
    *(
        ("H6117", f"={label}", f"={name}", "differs", SOFT_STYLE_PAGE)
        for label in (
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
        )
        for name in (
            "effect.music.template:music:energetic",
            "music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.rolling",
            "music.spectrum",
        )
    ),
    *(
        ("H6125", f"={label}", f"={name}", "differs", SOFT_STYLE_RHYTHM)
        for label in (
            "pact1.1-fw1.03.01-hw1.00.03",
            "pact1.1-fw1.03.01-hw1.00.04",
            "pact1.1-fw1.03.99-hw1.00.03",
            "pact1.1-fw1.04.00-hw1.00.03",
            "pact1.1-fw1.04.00-hw1.00.04",
            "pact1.1-fw1.05.99-hw1.00.03",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.03",
            "pact1.1-fw1.06.99-hw1.00.04",
            "pact1.2-fw1.03.01-hw1.00.03",
        )
        for name in ("music.rhythm",)
    ),
    *(
        ("H6125", f"={label}", f"={name}", "differs", SOFT_STYLE_PAGE)
        for label in (
            "pact10.1-fw2.03.99-hw2.01.00",
            "pact10.1-fw3.00.99-hw3.00.00",
        )
        for name in (
            "effect.music.template:music:energetic",
            "music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.rolling",
            "music.spectrum",
        )
    ),
    *(
        ("H6127", f"={label}", f"={name}", "differs", SOFT_STYLE_RHYTHM)
        for label in (
            "pact1.1-fw1.03.01-hw1.00.03",
            "pact1.1-fw1.03.99-hw1.00.03",
            "pact1.1-fw1.04.00-hw1.00.03",
            "pact1.1-fw1.05.99-hw1.00.03",
            "pact1.1-fw1.06.00-hw1.00.01",
            "pact1.1-fw1.06.00-hw1.00.02",
            "pact1.1-fw1.06.00-hw1.00.03",
            "pact1.1-fw1.06.99-hw1.00.03",
            "pact1.2-fw1.03.01-hw1.00.03",
        )
        for name in ("music.rhythm",)
    ),
    *(
        ("H6127", f"={label}", f"={name}", "differs", SOFT_STYLE_PAGE)
        for label in (
            "pact10.1-fw2.03.99-hw2.01.00",
            "pact10.1-fw3.00.99-hw3.00.00",
        )
        for name in (
            "effect.music.template:music:energetic",
            "music.energetic",
            "music.energetic.sensitivity_50",
            "music.rhythm",
            "music.rolling",
            "music.spectrum",
        )
    ),
)
