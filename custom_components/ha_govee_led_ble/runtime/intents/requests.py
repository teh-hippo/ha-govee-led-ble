"""Device requests and their parameters."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields
from typing import Any, Literal

from ...models.geometry import SceneGroupLayout
from ...models.vocab import (
    BlankScreenPolicy,
    EffectKind,
    LayeredReply,
    Model,
    PictureStyle,
    Read,
    Register,
    VideoSetting,
    VideoSettings,
    VideoSubmode,
)
from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import guard
from ...protocol.writers import (
    effect_bodies,
    native_bodies,
    projector,
    section_palette,
    video_settings,
)
from ..status import FieldKey


@dataclass(frozen=True)
class Power:
    on: bool


@dataclass(frozen=True)
class Brightness:
    percent: int


@dataclass(frozen=True)
class Colour:
    rgb: Rgb


@dataclass(frozen=True)
class ColourTemp:
    kelvin: int


@dataclass(frozen=True)
class SegmentColour:
    groups: tuple[tuple[tuple[int, ...], Rgb], ...]  # one write per (segments, colour) group


@dataclass(frozen=True)
class SegmentGradient:
    """Three colours down each bulb, top first."""

    segments: tuple[int, ...]
    colours: tuple[Rgb, Rgb, Rgb]


@dataclass(frozen=True)
class SegmentBrightness:
    segments: tuple[int, ...]
    percent: int
    reported: bool = field(default=False, kw_only=True, compare=False)  # repeated from the lamp, not asked for


@dataclass(frozen=True)
class SegmentColourTemp:
    segments: tuple[int, ...]
    kelvin: int
    companion: Rgb | None = None


@dataclass(frozen=True)
class WhiteSource:
    kelvin: int | None = None
    level: int | None = None

    def __post_init__(self) -> None:
        if (self.kelvin is None) == (self.level is None):
            raise ValueError("a white source write sets either temperature or level")


@dataclass(frozen=True)
class RippleSpeed:
    speed: int


@dataclass(frozen=True)
class PartPower:
    """Switch one part of the lamp on or off."""

    key: str
    on: bool
    mask: int | None = None  # filled from a fresh read while the device lock is held


@dataclass(frozen=True)
class SwapParts:
    """Exchange parts without asserting an absolute orientation."""


@dataclass(frozen=True)
class Query:
    read: Read
    group: int = 0  # segment page, 1-based


@dataclass(frozen=True)
class Scene:
    key: str  # catalogue selector name
    speed: int | None = None  # a speed option the scene offers; None: its default
    body: bytes | None = None  # the user's own version of the scene; None: the catalogue's


@dataclass(frozen=True)
class SceneGroups:
    keys: tuple[str, ...]


@dataclass(frozen=True)
class SetSceneGroupLayout:
    """Divide the installed lights into new scene groups, only while the lamp still reports `expected`."""

    expected: SceneGroupLayout
    groups: SceneGroupLayout


@dataclass(frozen=True)
class MusicIntent:
    mode: str
    retained: int = field(default=0, kw_only=True)
    sensitivity: int | None = None  # None: the model's default
    calm: bool | None = None
    colour: Rgb | None = None
    palette: tuple[Rgb, ...] | None = None
    parameters: tuple[tuple[str, Any], ...] = ()
    auto_colour: bool = False
    power_on: bool = True
    sensitivity_only: bool = False
    colour_target: str | None = None
    whole_colour: bool = False
    part_palettes: tuple[tuple[str, tuple[Rgb, ...]], ...] = ()


@dataclass(frozen=True)
class VideoIntent:
    """A setting left None keeps the current value where applicable."""

    mode: str
    whole_screen: bool | int | None = None
    saturation: int | None = None
    sound_effects: bool | None = None
    softness: int | None = None
    brightness: int | None = None
    settings: tuple[VideoSettingIntent, ...] = ()
    submode: VideoSubmode | None = None
    inline_zones: tuple[int | None, int | None, int | None, int | None] | None = None
    picture_style: PictureStyle | None = None
    mode_saturation: int | None = None  # HDR lamps repeat this byte; their saturation is a separate setting
    # Fields repeated from the lamp rather than asked for.
    reported: frozenset[str] = field(default=frozenset(), compare=False)


VIDEO_MODE_FIELDS = tuple(f.name for f in fields(VideoSettings))


@dataclass(frozen=True)
class InitialiseProjector:
    """Replace the native appearance only on explicit request."""


@dataclass(frozen=True)
class RefreshInstallation:
    """Ask the lamp to recount its installed lights."""


@dataclass(frozen=True)
class CalibrateWhiteBalance:
    """Start one calibration, not a persistent white-balance setting."""


@dataclass(frozen=True)
class WhiteBalance:
    position: int  # from 1


@dataclass(frozen=True)
class EdgeBrightness:
    levels: tuple[int, ...]  # in the model's edge order
    reported: bool = field(default=False, kw_only=True, compare=False)

    def frames(self, m: Model, retained: bytes | None = None) -> list[bytes]:
        """A shared register is valid to plan, but cannot be encoded until its pair is read."""
        _require(m, VideoSetting.RELATIVE_BRIGHTNESS)
        assert m.video is not None
        if m.video.inline_zones and not m.video.independent_zone_register:
            raise ValueError("inline video brightness requires a fresh mode reply")
        if len(self.levels) != len(m.video.brightness_zones):
            raise ValueError(f"relative brightness needs a level for each of {', '.join(m.video.brightness_zones)}")
        if not self.reported and any(type(level) is not int or not 1 <= level <= PERCENT_MAX for level in self.levels):
            raise ValueError("relative brightness needs one percentage per edge")
        if m.edge_evidence is Read.RELATIVE_BRIGHTNESS and retained is None:
            return []
        return guard(m.schema, [video_settings.relative_brightness(self.levels, retained or b"")], m.transfers)


@dataclass(frozen=True)
class BlankScreen:
    enabled: bool
    policy: BlankScreenPolicy | None = None


@dataclass(frozen=True)
class WholeRelativeBrightness:
    level: int


@dataclass(frozen=True)
class HdrContrast:
    position: int


@dataclass(frozen=True)
class BlackBorder:
    enabled: bool


@dataclass(frozen=True)
class HdmiSetting:
    read: Read
    value: int | tuple[int, ...]
    reported: bool = field(default=False, kw_only=True, compare=False)


type VideoSettingIntent = (
    WhiteBalance | EdgeBrightness | WholeRelativeBrightness | BlankScreen | BlackBorder | HdrContrast | HdmiSetting
)


DISPLAY_SETTING = "display_setting"


DREAMVIEW_MODULE, DREAMVIEW_SAME_BRIGHTNESS = "dreamview_module", "same_brightness"  # the query and its setting


@dataclass(frozen=True)
class DreamviewSwitch:
    enabled: bool


@dataclass(frozen=True)
class DreamviewSaturation:
    percent: int


@dataclass(frozen=True)
class DreamviewSample:
    area: str  # all, part
    content: str  # game, movie


@dataclass(frozen=True)
class DreamviewSound:
    enabled: bool
    softness: int


@dataclass(frozen=True)
class DreamviewSameBrightness:
    enabled: bool


@dataclass(frozen=True)
class DreamviewMemberBrightness:
    position: int  # 0 is the lamp itself, or the whole group with one brightness; members from 1
    level: int


@dataclass(frozen=True)
class DreamviewMemberConnection:
    member: int  # from 0, in group order
    connected: bool


type DreamviewIntent = (
    DreamviewSwitch
    | DreamviewSaturation
    | DreamviewSample
    | DreamviewSound
    | DreamviewSameBrightness
    | DreamviewMemberBrightness
    | DreamviewMemberConnection
)


_DREAMVIEW_EVIDENCE: dict[type, Read] = {
    DreamviewSwitch: Read.DREAMVIEW,
    DreamviewSaturation: Read.DREAMVIEW_SATURATION,
    DreamviewSample: Read.DREAMVIEW_SAMPLE,
    DreamviewSound: Read.DREAMVIEW_SOUND,
    DreamviewSameBrightness: Read.DREAMVIEW_SAME_BRIGHTNESS,
    DreamviewMemberBrightness: Read.DREAMVIEW_BRIGHTNESS,
    DreamviewMemberConnection: Read.DREAMVIEW_MEMBERS,
}


DREAMVIEW_INTENTS = tuple(_DREAMVIEW_EVIDENCE)


@dataclass(frozen=True)
class SetRegister:
    register: Register
    value: int
    track: int | None = None

    def playback(self) -> bytes:
        if self.track is None:
            raise ValueError("playback requires the current track")
        return projector.playback(self.track, self.value)


@dataclass(frozen=True)
class SetLightCount:
    count: int


@dataclass(frozen=True)
class SetLogo:
    colour: Rgb | None = None
    brightness: int | None = None


@dataclass(frozen=True)
class SetLowBlueLight:
    enabled: bool
    level: int | None = None


@dataclass(frozen=True)
class PaintDiy:
    """A painted DIY body: zero-based segment groups sharing one fill, activated by `code`."""

    effect: int
    speed: int
    brightness: int
    background: Rgb
    groups: tuple[tuple[Rgb, tuple[int, ...]], ...]
    code: int


@dataclass(frozen=True)
class PaletteDiy:
    """A palette DIY body: one family and variant, or a combination of them, activated by `code`."""

    pairs: tuple[tuple[int, int], ...]
    speed: int
    palette: tuple[Rgb, ...]
    combined: bool
    code: int
    layout: Literal["standard", "strike", "bulb"] = "standard"
    tail: tuple[int, ...] = ()
    sections: tuple[section_palette.Section, ...] = ()
    bulb: effect_bodies.BulbSettings | effect_bodies.ChromaticSettings = field(
        default_factory=effect_bodies.BulbSettings
    )


@dataclass(frozen=True)
class LayeredEffect:
    """Authored layers uploaded like a layered scene and activated through scene `code`."""

    layers: tuple[effect_bodies.Layer, ...]
    code: int
    scene: bool = False
    reply: LayeredReply = "status"


@dataclass(frozen=True)
class SourceEffect:
    kind: EffectKind
    target: str
    code: int
    speed: int | None = None
    palette: tuple[Rgb, ...] = ()


@dataclass(frozen=True)
class AuthoredUpload:
    kind: EffectKind
    code: int
    payload: bytes


@dataclass(frozen=True)
class NativeEffect:
    body: native_bodies.Body
    code: int
    family: int
    scene: bool = False  # the lamp's own scene, started as a scene; else authored content, started as its route says
    speeds: tuple[int, ...] = ()
    spatial: bool = False


Uploaded = PaintDiy | PaletteDiy | LayeredEffect | NativeEffect | SourceEffect | AuthoredUpload


@dataclass(frozen=True)
class Snapshot:
    """A replayable effect or static appearance and the settings to restore if changed."""

    appearance: Mapping[FieldKey, object] | None
    effect: Scene | SceneGroups | MusicIntent | VideoIntent | Uploaded | None = None
    settings: Mapping[FieldKey, object] = field(default_factory=dict)


@dataclass(frozen=True)
class PutBack:
    """Leave whatever runs and put a snapshot back, as one request. Power is never touched."""

    snapshot: Snapshot


type Intent = (
    Power
    | Brightness
    | Colour
    | ColourTemp
    | SegmentColour
    | SegmentGradient
    | SegmentBrightness
    | SegmentColourTemp
    | PartPower
    | WhiteSource
    | RippleSpeed
    | SwapParts
    | Query
    | Scene
    | SceneGroups
    | SetSceneGroupLayout
    | MusicIntent
    | VideoIntent
    | CalibrateWhiteBalance
    | RefreshInstallation
    | InitialiseProjector
    | projector.SourceEdit
    | WhiteBalance
    | EdgeBrightness
    | BlankScreen
    | BlackBorder
    | HdmiSetting
    | HdrContrast
    | WholeRelativeBrightness
    | SetRegister
    | SetLightCount
    | SetLogo
    | SetLowBlueLight
    | DreamviewIntent
    | Uploaded
    | PutBack
)


type Saved = Callable[[Intent], Intent | None]


def _require(m: Model, setting: VideoSetting) -> None:
    if setting not in m.video_settings:
        raise ValueError(f"{m.sku} with this firmware does not support video {setting}")
