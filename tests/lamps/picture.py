"""Video choices for made-up screens."""

from custom_components.ha_govee_led_ble.models.video import capture_region_video
from custom_components.ha_govee_led_ble.models.vocab import BlankScreenTimerChoices, VideoSettings

CAPTURE_REGION_VIDEO = capture_region_video(
    levels=(1, 100),
    start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    whole_screen=False,
    start_level=50,
    remembers=True,
)
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    low_brightness=(*range(5, 60), *range(60, 301, 60)), same_tone=tuple(range(120, 1801, 60))
)
