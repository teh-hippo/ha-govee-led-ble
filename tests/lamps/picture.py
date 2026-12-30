"""Video choices for made-up screens."""

from custom_components.ha_govee_led_ble.models.status import exactly_one
from custom_components.ha_govee_led_ble.models.video import AreaNames, VideoNames, capture_region_video
from custom_components.ha_govee_led_ble.models.vocab import (
    BlankDetection,
    BlankScreenTimerChoices,
    SentDelay,
    VideoSettings,
)

NAMES = VideoNames(
    saturation="Saturation",
    sound_effects="Sound effects",
    softness="Softness",
    relative_brightness="Relative brightness",
    whole_relative_brightness="Relative brightness",
    white_balance="White balance",
    blank_screen="Blank screen",
    black_border="Black bar elimination",
    edges=("Left", "Top", "Right", "Bottom"),
)
CAPTURE_REGION_VIDEO = capture_region_video(
    levels=(1, 100),
    start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    whole_screen=False,
    start_level=50,
    areas=AreaNames("Capture region", "Capture area", "Full screen", "Part screen"),
    start_sound=False,
    remembers=True,
    partial_edits=True,
    sound_is_on=exactly_one,
)
LOW_BRIGHTNESS_DETECTION = BlankDetection(1, "Low brightness", "Duration")
SAME_TONE_DETECTION = BlankDetection(2, "Same tone", "Duration")
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    detections=(LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION),
    low_brightness=(*range(5, 60), *range(60, 301, 60)),
    same_tone=tuple(range(120, 1801, 60)),
    low_brightness_sent=SentDelay(5, 300, 10),
    same_tone_sent=SentDelay(120, 1800, 300),
)
