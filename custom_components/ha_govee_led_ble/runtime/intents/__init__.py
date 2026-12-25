"""Validate requests and guard outgoing frames against the model schema."""

from ...models.product import Resolved
from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import guard
from .controls import _device_frames, _dreamview
from .controls import brightness_segments as brightness_segments
from .controls import cancel_light_count as cancel_light_count
from .controls import combined_query as combined_query
from .controls import first_sound as first_sound
from .controls import kelvin_segments as kelvin_segments
from .controls import lamp_part as lamp_part
from .controls import lit as lit
from .controls import low_blue_light_frame as low_blue_light_frame
from .effects import _authored, _native, _scene, _source_effect, _uploaded
from .effects import preset_scene as preset_scene
from .music import _music_frames
from .requests import DISPLAY_SETTING as DISPLAY_SETTING
from .requests import DREAMVIEW_INTENTS as DREAMVIEW_INTENTS
from .requests import DREAMVIEW_MODULE as DREAMVIEW_MODULE
from .requests import DREAMVIEW_SAME_BRIGHTNESS as DREAMVIEW_SAME_BRIGHTNESS
from .requests import VIDEO_MODE_FIELDS as VIDEO_MODE_FIELDS
from .requests import AuthoredUpload as AuthoredUpload
from .requests import BlackBorder as BlackBorder
from .requests import BlankScreen as BlankScreen
from .requests import Brightness as Brightness
from .requests import BulbColours as BulbColours
from .requests import CalibrateHdr as CalibrateHdr
from .requests import CalibrateWhiteBalance as CalibrateWhiteBalance
from .requests import Colour as Colour
from .requests import ColourTemp as ColourTemp
from .requests import DisconnectSpeaker as DisconnectSpeaker
from .requests import DreamviewIntent as DreamviewIntent
from .requests import DreamviewMemberBrightness as DreamviewMemberBrightness
from .requests import DreamviewMemberConnection as DreamviewMemberConnection
from .requests import DreamviewSameBrightness as DreamviewSameBrightness
from .requests import DreamviewSample as DreamviewSample
from .requests import DreamviewSaturation as DreamviewSaturation
from .requests import DreamviewSound as DreamviewSound
from .requests import DreamviewSwitch as DreamviewSwitch
from .requests import EdgeBrightness as EdgeBrightness
from .requests import HdmiSetting as HdmiSetting
from .requests import HdrContrast as HdrContrast
from .requests import InitialiseProjector as InitialiseProjector
from .requests import Intent as Intent
from .requests import LayeredEffect as LayeredEffect
from .requests import MusicIntent as MusicIntent
from .requests import NativeEffect as NativeEffect
from .requests import PaintDiy as PaintDiy
from .requests import PaletteDiy as PaletteDiy
from .requests import PartPower as PartPower
from .requests import Power as Power
from .requests import PutBack as PutBack
from .requests import Query as Query
from .requests import RefreshInstallation as RefreshInstallation
from .requests import RippleSpeed as RippleSpeed
from .requests import Saved as Saved
from .requests import Scene as Scene
from .requests import SceneGroups as SceneGroups
from .requests import SegmentBrightness as SegmentBrightness
from .requests import SegmentColour as SegmentColour
from .requests import SegmentColourTemp as SegmentColourTemp
from .requests import SetLightCount as SetLightCount
from .requests import SetLogo as SetLogo
from .requests import SetLowBlueLight as SetLowBlueLight
from .requests import SetRegister as SetRegister
from .requests import SetSceneGroupLayout as SetSceneGroupLayout
from .requests import Snapshot as Snapshot
from .requests import SourceEffect as SourceEffect
from .requests import SwapParts as SwapParts
from .requests import Uploaded as Uploaded
from .requests import VideoIntent as VideoIntent
from .requests import VideoSettingIntent as VideoSettingIntent
from .requests import WhiteBalance as WhiteBalance
from .requests import WhiteSource as WhiteSource
from .requests import WholeRelativeBrightness as WholeRelativeBrightness
from .scene_groups import group_codes as group_codes
from .scene_groups import scene_group_frames, scene_group_layout_frames
from .state import CAPABILITIES as CAPABILITIES
from .state import also_changed as also_changed
from .state import capability as capability
from .state import complete as complete
from .state import effect_kind as effect_kind
from .state import evidence as evidence
from .state import leaves as leaves
from .state import restore as restore
from .state import resumed as resumed
from .state import setting_fields as setting_fields
from .state import steps as steps
from .state import unsaved as unsaved
from .video import PICTURE_PARAMETERS as PICTURE_PARAMETERS
from .video import PictureSettings as PictureSettings
from .video import _hdmi_mode, _hdmi_setting, _video, _video_setting
from .video import check_video as check_video
from .video import initial_video as initial_video
from .video import inline_video as inline_video
from .video import picture_capture_video as picture_capture_video
from .video import picture_video_settings as picture_video_settings
from .video import video_source as video_source


def frames(m: Resolved, intent: Intent, *, defer_edges: bool = False) -> list[bytes]:
    """Build an intent's frames for a model with its rules applied, refusing anything its schema rejects."""
    cap = capability(intent)
    if cap is not None and cap not in m.capabilities:
        raise ValueError(f"{m.sku} does not support {cap}")
    kind = effect_kind(intent)
    if kind is not None and kind not in m.effects:
        raise ValueError(f"{m.sku} with this identity takes no {kind.replace('_', ' ')} effects")
    if isinstance(intent, SegmentBrightness):
        _check_section_level(m, intent)
    if isinstance(intent, EdgeBrightness):
        built = intent.frames(m)
        if not built and not defer_edges:
            raise ValueError("relative brightness requires a fresh edge reply")
        return built
    return guard(m.schema, _build(m, intent), m.transfers)


def _check_section_level(m: Resolved, intent: SegmentBrightness) -> None:
    """Limit what was asked for. A level repeated from the lamp was not."""
    low = m.status.part_status.lowest_section_level
    if not intent.reported and not low <= intent.percent <= PERCENT_MAX:
        raise ValueError(f"section brightness must be between {low} and {PERCENT_MAX}")


def _build(m: Resolved, intent: Intent) -> list[bytes]:
    if own := m.own.commands.get(type(intent).__name__):
        return own(m, intent)
    match intent:
        case SourceEffect():
            return _source_effect(m, intent)
        case Scene(key, speed, body):
            return _scene(m, key, speed, body)
        case SceneGroups():
            return scene_group_frames(m, intent)
        case SetSceneGroupLayout():
            return scene_group_layout_frames(m, intent)
        case MusicIntent():
            return _music_frames(m, intent)
        case VideoIntent():
            return _hdmi_mode(m, intent) if m.video and m.video.hdmi else [_video(m, intent)]
        case HdmiSetting():
            return [_hdmi_setting(m, intent)]
        case WhiteBalance() | BlankScreen() | BlackBorder() | HdrContrast() | WholeRelativeBrightness():
            return [_video_setting(m, intent)]
        case AuthoredUpload():
            return _authored(m, intent)
        case NativeEffect():
            return _native(m, intent)
        case PaintDiy() | PaletteDiy() | LayeredEffect():
            return _uploaded(m, intent)
        case _ if isinstance(intent, DREAMVIEW_INTENTS):
            return [_dreamview(m, intent)]
    return _device_frames(m, intent)
