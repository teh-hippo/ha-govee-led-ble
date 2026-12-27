"""Known failures that span several models."""

from .reasons import DIY_DESTINATION_FROM_ONE, SECTION_WHITE, Failure

ENERGETIC_BODY = "the reference uploads the energetic colours before selecting the mode; master only selected it"
_LIGHT_COUNTS = ("geometry.ic29.", "geometry.ic30.", "geometry.ic60.")
REPORTED_ZERO = "the reference sends a reported brightness of zero back; Home Assistant still asks for at least one"
_SECTION_WHITE_REFUSED = {
    "H1AB2": ("", ("", "geometry.ic1.", "geometry.ic9.", "geometry.ic21.")),
    "H605C": ("", ("", "geometry.ic29.", "geometry.ic30.", "geometry.ic60.")),
    "H8604": ("pact", ("", "geometry.ic1.", "geometry.ic30.", "geometry.ic60.")),
    **dict.fromkeys(("H617A", "H617C", "H617E", "H617F", "H618A", "H619A"), ("", ("",))),
}
FAILURES: tuple[Failure, ...] = (
    *(
        (sku, label, f"{prefix}segment.color_temp.", "refused", SECTION_WHITE)
        for sku, (label, prefixes) in _SECTION_WHITE_REFUSED.items()
        for prefix in prefixes
    ),
    *((sku, "", "=brightness.0", "extra", REPORTED_ZERO) for sku in ("H600A", "H6093")),
    *(
        (sku, f"=pact1.1-fw{firmware}-hw2.01.00", "=brightness.0", "extra", REPORTED_ZERO)
        for sku, firmware in (
            ("H6102", "2.04.00"),
            ("H6117", "1.06.00"),
            ("H6117", "2.04.00"),
            ("H6125", "1.03.01"),
            ("H6125", "2.04.00"),
            ("H6127", "2.04.00"),
        )
    ),
    *(
        (sku, label, f"={prefix}effect.single-layer.template:{template}", "refused", DIY_DESTINATION_FROM_ONE)
        for sku, label, counts in (
            ("H1AB2", "unidentified", (1, 9, 21)),
            ("H612A", "pact", (1,)),
            ("H61E5", "pact", (1, 30)),
            ("H61F5", "", (21, 80, 81, 100, 101)),
        )
        for prefix in ("", *(f"geometry.ic{count}." for count in counts))
        for template in ("paint", "single:0:0")
    ),
    *(
        (sku, "", f"{prefix}{name}", "differs", ENERGETIC_BODY)
        for sku, prefixes in (("H6099", ("", *_LIGHT_COUNTS)), ("H70C2", ("",)))
        for prefix in prefixes
        for name in ("music.energetic", "effect.music.template:music:energetic")
    ),
)
