"""Light capabilities and their common combinations."""

from enum import StrEnum


class Capability(StrEnum):
    POWER = "power"
    BRIGHTNESS = "brightness"
    RGB = "rgb"
    COLOUR_TEMP = "colour_temp"
    SEGMENT_RGB = "segment_rgb"
    SEGMENT_BRIGHTNESS = "segment_brightness"
    SEGMENT_COLOUR_TEMP = "segment_colour_temp"
    SCENE = "scene"
    MUSIC = "music"
    VIDEO = "video"  # the lamp follows a screen through its camera


segmented_rgbic = frozenset(
    {
        Capability.POWER,
        Capability.BRIGHTNESS,
        Capability.RGB,
        Capability.COLOUR_TEMP,
        Capability.SCENE,
        Capability.MUSIC,
        Capability.SEGMENT_RGB,
        Capability.SEGMENT_BRIGHTNESS,
        Capability.SEGMENT_COLOUR_TEMP,
    }
)
