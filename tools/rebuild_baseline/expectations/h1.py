"""Known failures for H1771 to H1AB2."""

from .reasons import (
    DIY_DESTINATION_FROM_ONE,
    LIVE_SCREEN_COLOUR_MODE_SELECTOR,
    NORMAL_TEMPLATES,
    SCENE_AS_CATALOGUED,
    Failure,
)

H1A43_SECTIONS = (
    "Master always addressed fifteen sections.  The reference limits the section mask to the installed IC count "
    "below fifteen, so a single IC takes mask 01 00 and cannot address section two."
)
CATALOGUE_SCENE_SPEED = (
    "Master sent the raw scene body.  The reference applies the catalogue default speed to Fire and Forest."
)
SLEEP_SCENE_UPLOAD = "master only selected the eight sleep scenes; the reference uploads each one first"
FAILURES: tuple[Failure, ...] = (
    ("H1A42", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    *(
        ("H1A42", "unidentified", prefix + name, kind, reason)
        for prefix in ("", "geometry.ic1.", "geometry.ic3.", "geometry.ic4.", "geometry.ic5.")
        for name, kind, reason in (
            ("scene.fire", "differs", CATALOGUE_SCENE_SPEED),
            ("scene.forest", "differs", CATALOGUE_SCENE_SPEED),
            ("effect.advanced.template:native-diy:501", "refused", NORMAL_TEMPLATES),
            ("effect.single-layer.template:paint", "refused", "The editor allocates destinations 1..240, not zero."),
            (
                "effect.single-layer.template:single:0:0",
                "refused",
                "The editor allocates destinations 1..240, not zero.",
            ),
        )
    ),
    *(
        (
            "H1A42",
            "unidentified",
            name,
            "differs",
            "The RGBIC screen scales companion parameters to the installed IC count rather than fixed defaults.",
        )
        for name in ("geometry.ic4.music.piano_keys", "geometry.ic5.music.piano_keys")
    ),
    ("H1A43", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H1A43", "unidentified", "geometry.ic1.color_temp.", "differs", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.rgb.", "differs", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.brightness.all.", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.brightness.half.", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.all", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.half", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color.two_groups", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color_temp.all", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.segment.color_temp.half", "refused", H1A43_SECTIONS),
    ("H1A43", "unidentified", "geometry.ic1.scene.fire", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "geometry.ic1.scene.forest", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "scene.fire", "differs", CATALOGUE_SCENE_SPEED),
    ("H1A43", "unidentified", "scene.forest", "differs", CATALOGUE_SCENE_SPEED),
    ("H1AB2", "unidentified", "query.colour_mode", "differs", LIVE_SCREEN_COLOUR_MODE_SELECTOR),
    ("H1AB2", "unidentified", "geometry.ic1.scene.aurora", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic1.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic1.scene.glacier", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic9.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic9.scene.glacier", "differs", SCENE_AS_CATALOGUED),
    ("H1AB2", "unidentified", "geometry.ic21.scene.dance party", "differs", SCENE_AS_CATALOGUED),
    ("H1771", "unidentified", "effect.single-layer.template:h1771:0:0", "refused", DIY_DESTINATION_FROM_ONE),
    ("H1771", "", "scene.tranquility", "differs", SLEEP_SCENE_UPLOAD),
)
