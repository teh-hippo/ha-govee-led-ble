"""Blank screen delays the backlight offers."""

from ..vocab import BlankScreenTimerChoices

BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(low_brightness=(*range(10, 60), *range(60, 301, 60)))
