"""Video as the H6097 takes it."""

from ..status import exactly_one
from ..video import AreaNames, VideoNames, WhiteBalanceScale, capture_region_video
from ..vocab import (
    BlankDetection,
    BlankScreenTimerChoices,
    Read,
    SentDelay,
    VideoSettings,
)

VIDEO = capture_region_video(
    levels=(1, 100),
    start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
    whole_screen=False,
    start_level=50,
    areas=AreaNames("Capture region", "Capture area", "Whole", "Part"),
    start_sound=False,
    remembers=True,
    partial_edits=True,
    sound_is_on=exactly_one,
)
WHITE_BALANCE = WhiteBalanceScale(
    scale=range(1, 101),
    adjustable=True,
    start=None,
    evidence=Read.WHITE_BALANCE,
)
LOW_BRIGHTNESS_DETECTION = BlankDetection(1, "Low Brightness", "Duration")
SAME_TONE_DETECTION = BlankDetection(2, "Same Hue", "Duration")
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    detections=(LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION),
    low_brightness=(*range(5, 60), *range(60, 301, 60)),
    same_tone=tuple(range(120, 1801, 60)),
    low_brightness_sent=SentDelay(5, 300, 10),
    same_tone_sent=SentDelay(120, 1800, 300),
)

NAMES = VideoNames(
    saturation="Saturation",
    sound_effects="Sound Effects",
    softness="Softness",
    relative_brightness="Relative brightness",
    whole_relative_brightness=None,
    white_balance="White Balance",
    blank_screen="Blank Screen Settings",
    black_border="Black Bar Elimination",
    edges=("Left", "Top", "Right", "Bottom"),
)
