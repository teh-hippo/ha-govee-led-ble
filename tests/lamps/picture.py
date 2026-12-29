"""Video choices for made-up screens."""

from custom_components.ha_govee_led_ble.models.video import capture_region_video
from custom_components.ha_govee_led_ble.models.vocab import (
    LOW_BRIGHTNESS_DETECTION,
    SAME_TONE_DETECTION,
    BlankScreenTimerChoices,
    VideoSettings,
)

CAPTURE_REGION_VIDEO = capture_region_video(
    levels=(1, 100),
    start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    whole_screen=False,
    start_level=50,
    area_labels=("Full screen", "Part screen"),
    start_sound=False,
    remembers=True,
)
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    detections=(LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION),
    low_brightness=(*range(5, 60), *range(60, 301, 60)),
    same_tone=tuple(range(120, 1801, 60)),
)
