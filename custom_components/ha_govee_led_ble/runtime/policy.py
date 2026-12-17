"""Decide which operations need current device state or strict acknowledgements."""

from ..models.vocab import (
    Model,
    SectionLayout,
)
from . import intents
from .intents import Intent


def build_under_lock(model: Model, intent: Intent) -> bool:
    if model.video and model.video.hdmi and isinstance(intent, intents.HdmiSetting | intents.VideoIntent):
        return True
    if isinstance(intent, intents.CalibrateWhiteBalance | intents.RefreshInstallation | intents.InitialiseProjector):
        return True
    if not isinstance(model.geometry.sections, SectionLayout):
        return False
    if isinstance(intent, intents.PutBack):
        return intent.snapshot.effect is None or isinstance(intent.snapshot.effect, intents.MusicIntent)
    return isinstance(
        intent,
        intents.Colour
        | intents.ColourTemp
        | intents.SegmentColour
        | intents.SegmentColourTemp
        | intents.SegmentBrightness
        | intents.LayeredEffect
        | intents.MusicIntent,
    )


def requires_dreamview_ack(model: Model, intent: Intent) -> bool:
    return (
        isinstance(intent, intents.DREAMVIEW_INTENTS)
        and model.dreamview is not None
        and model.dreamview.max_members is None
    )
