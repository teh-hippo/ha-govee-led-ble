"""Decide which operations need current device state or strict acknowledgements."""

from ..models.product import Resolved
from ..models.vocab import (
    Register,
    SectionLayout,
)
from . import intents
from .intents import Intent


def build_under_lock(model: Resolved, intent: Intent) -> bool:
    if uses_scene_groups(intent):
        return True
    if model.video and model.video.hdmi and isinstance(intent, intents.HdmiSetting | intents.VideoIntent):
        return True
    if isinstance(intent, intents.CalibrateWhiteBalance | intents.RefreshInstallation | intents.InitialiseProjector):
        return True
    if not isinstance(model.geometry.sections, SectionLayout):
        return False
    return isinstance(
        intent,
        intents.Colour
        | intents.ColourTemp
        | intents.SegmentColour
        | intents.SegmentColourTemp
        | intents.SegmentBrightness
        | intents.LayeredEffect
        | intents.MusicIntent
        | intents.PutBack,
    )


def uses_scene_groups(intent: Intent) -> bool:
    return isinstance(intent, intents.SceneGroups | intents.SetSceneGroupLayout)


def changes_scene_layout(intent: Intent) -> bool:
    return isinstance(intent, intents.SetLightCount | intents.RefreshInstallation) or (
        isinstance(intent, intents.SetRegister)
        and intent.register in {Register.CONFIGURED_STRINGS, Register.STRIP_DIRECTION}
    )


def requires_dreamview_ack(model: Resolved, intent: Intent) -> bool:
    return (
        isinstance(intent, intents.DREAMVIEW_INTENTS)
        and model.dreamview is not None
        and model.dreamview.max_members is None
    )
