"""Reasons and record selections that more than one model's known failures share."""

type Failure = tuple[str, str, str, str, str]
"""(sku, label prefix, name prefix, kind, reason): see the package docstring."""
SCENE_AS_CATALOGUED = (
    "master fitted a layered scene to the light count and folded its layer options on some lamps; the reference sends "
    "a catalogue scene as the catalogue gives it, at the speed chosen, and the rebuild follows it (decided 2026-12-07)"
)
NORMAL_TEMPLATES = (
    "Master offered generic template 501. The reference editor offers variants 20..32; 501 is a scene selector, "
    "not a template ID."
)
UNLISTED_PROTOCOL = "master narrows an unlisted protocol ID; the rebuild treats it as the newest listed ID"
H6046_NO_PROTOCOL = (
    "master withholds these actions without an advertised protocol ID; the rebuild retains the reference's "
    "product-type controls when no protocol ID is advertised"
)
LIVE_SCREEN_COLOUR_MODE_SELECTOR = (
    "master queried colour mode with selector 0 from an unrouted screen; the live reference screen sends selector 1"
)
MUSIC_KEEPS_COLOUR = (
    "Master zeroed the colour of automatic music; the reference sends the colour last chosen, red until one is."
)
BLANK_SCREEN_UNREAD_SAME_TONE = (
    "Master sent a two-minute same-tone delay without a read; the reference replaces an unread delay with five minutes."
)
RETAINED_EDGE_PAIR = "The recorded input lacks the current pair the reference retains after the four edge levels."
DIY_DESTINATION_FROM_ONE = (
    "master accepted destination 0, while the reference allocates saved DIY effects at destinations 1 through 240"
)
H6102_RGB_MUSIC = (
    "effect.music.template:music:energetic",
    "music.energetic",
    "music.rhythm",
    "music.rolling",
    "music.spectrum",
    "rgb.",
)
H6102_SCENES = ("scene.awaken c", "scene.dracarys", "scene.green reign", "scene.halloween-a")
CATALOGUE_FORMAT_ONE = "master allowed uploads; catalogue format 1 requires firmware 1.06.00 and hardware 1.00.03"
H6127_OUTSIDE_MUSIC_BANDS = (
    "pact10.1-fw2.04.00-hw2.00.99",
    "pact10.1-fw2.04.00-hw2.02.00",
    "pact10.1-fw2.04.00-hw2.99.99",
    "pact10.1-fw3.01.00-hw3.04.00",
    "pact10.1-fw3.01.00-hw3.04.99",
    "pact10.1-fw4.01.00-hw4.00.00",
)
H6127_UNLISTED = ("pact1.1-fw2.04.00", "pact10.4-fw2.04.00")
H6127_FULL = (*H6127_OUTSIDE_MUSIC_BANDS, *H6127_UNLISTED)
SECTION_WHITE = "The reference offers white on whole lamps only for this product type; master also sent it to sections."
