"""Device requests and their parameters."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from typing import Any

from ...models.appearance import AppearanceEdit
from ...models.editing import OwnBody
from ...models.geometry import SceneGroupLayout
from ...models.product import Resolved
from ...models.video import VIDEO_ZONES, VideoRequest
from ...models.vocab import (
    BlankScreenPolicy,
    EffectName,
    LayeredReply,
    Read,
    ReadName,
    RegisterName,
    VideoSetting,
    VideoSettings,
)
from ...protocol.converters import Rgb
from ...protocol.frame import guard
from ...protocol.writers import (
    effect_bodies,
    video_settings,
)
from ..status import FieldKey


@dataclass(frozen=True)
class Power:
    on: bool


@dataclass(frozen=True)
class Brightness:
    percent: int


type BulbColours = tuple[Rgb, ...]  # one for each part of a bulb


@dataclass(frozen=True)
class Colour:
    rgb: Rgb


@dataclass(frozen=True)
class ColourTemp:
    kelvin: int


@dataclass(frozen=True)
class SegmentColour:
    # One write per (segments, colour) group; the colours of a bulb's parts run down it, top first.
    groups: tuple[tuple[tuple[int, ...], Rgb | BulbColours], ...]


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
class PartPower:
    """Switch one part of the lamp on or off."""

    key: str
    on: bool
    mask: int | None = None  # filled from a fresh read while the device lock is held


@dataclass(frozen=True)
class RemotePairing:
    """Pair the lamp's own remote, or forget it."""

    pair: bool


@dataclass(frozen=True)
class RunAction:
    """Do something once that the lamp declares by name."""

    name: str
    options: Mapping[str, Any] = field(default_factory=dict)  # those chosen; the rest take their defaults


@dataclass(frozen=True)
class Query:
    read: ReadName
    group: int = 0  # segment page, 1-based
    standalone: bool = field(default=False, kw_only=True)


@dataclass(frozen=True)
class Scene:
    key: str  # catalogue selector name
    speed: int | None = None  # a speed option the scene offers; None: its default
    body: bytes | None = None  # the user's own version of the scene; None: the catalogue's
    colour: int | None = None  # a hue turn the lamp offers; None: where the lamp starts


@dataclass(frozen=True)
class SceneGroups:
    keys: tuple[str, ...]
    # The lamp's saved version of each, in the same order; None: the catalogue's.
    saved: tuple[Scene | None, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class SetSceneGroupLayout:
    """Divide the installed lights into new scene groups, only while the lamp still reports `expected`."""

    expected: SceneGroupLayout
    groups: SceneGroupLayout


@dataclass(frozen=True)
class MusicIntent:
    mode: str
    retained: int | None = field(default=None, kw_only=True)  # the sensitivity the lamp reported
    sensitivity: int | None = None  # None: the model's default
    calm: bool | None = None
    colour: Rgb | None = None
    palette: tuple[Rgb, ...] | None = None
    parameters: tuple[tuple[str, Any], ...] = ()
    auto_colour: bool = False
    sensitivity_only: bool = False
    colour_target: str | None = None
    whole_colour: bool = False
    part_palettes: tuple[tuple[str, tuple[Rgb, ...]], ...] = ()
    kept_calm: bool | None = None  # sent with an effect that offers no style
    unshown_colour: Rgb | None = None  # sent with an effect that offers no colour
    kept_colour: Rgb | None = None  # sent along with automatic colour


@dataclass(frozen=True)
class VideoIntent(VideoRequest):
    """A setting left None keeps the current value where applicable."""

    settings: tuple[VideoSettingIntent, ...] = ()
    carried: tuple[tuple[str, object], ...] = ()  # further reported fields the command repeats
    # Fields repeated from the lamp rather than asked for.
    reported: frozenset[str] = field(default=frozenset(), compare=False)


VIDEO_MODE_FIELDS = tuple(f.name for f in fields(VideoSettings))


@dataclass(frozen=True)
class WhiteBalance:
    position: int  # from 1


@dataclass(frozen=True)
class EdgeBrightness:
    levels: tuple[int | None, ...]  # in the model's edge order; None: the lamp's own level

    def over(self, reported: Sequence[int]) -> tuple[int, ...]:
        """Every edge's level, given what the lamp just reported."""
        return tuple(own if level is None else level for level, own in zip(self.levels, reported, strict=True))

    def frames(
        self, m: Resolved, reported: Sequence[int] = (), retained: bytes | None = None, count: int | None = None
    ) -> list[bytes]:
        """A shared register is valid to plan, but cannot be encoded until its edges are read."""
        _require(m, VideoSetting.RELATIVE_BRIGHTNESS)
        assert m.video is not None
        if m.video.inline_zones:
            raise ValueError("inline video brightness requires a fresh mode reply")
        if len(self.levels) != len(VIDEO_ZONES):
            raise ValueError(f"relative brightness needs a level for each of {', '.join(VIDEO_ZONES)}")
        limits = m.video.edge_editor
        assert limits is not None
        asked = [level for level in self.levels if level is not None]
        if any(type(level) is not int or not limits.low <= level <= limits.high for level in asked):
            raise ValueError("relative brightness needs one percentage per edge")
        if m.edge_evidence == Read.RELATIVE_BRIGHTNESS and retained is None:
            return []
        levels = [level & 0xFF for level in self.over(reported or asked)]  # some lamps report signed levels
        if retained and count == len(levels) + len(retained):
            return guard(m.schema, [video_settings.relative_brightness((*levels, *retained), b"")], m.transfers)
        return guard(m.schema, [video_settings.relative_brightness(levels, retained or b"")], m.transfers)


@dataclass(frozen=True)
class BlankScreen:
    enabled: bool
    policy: BlankScreenPolicy | None = None


@dataclass(frozen=True)
class WholeRelativeBrightness:
    level: int


@dataclass(frozen=True)
class BlackBorder:
    enabled: bool


@dataclass(frozen=True)
class VideoRegister:
    """A setting that only some lamps have, by the read that shows it."""

    read: ReadName
    value: int | tuple[int, ...]


type VideoSettingIntent = (
    WhiteBalance | EdgeBrightness | WholeRelativeBrightness | BlankScreen | BlackBorder | VideoRegister
)


DISPLAY_SETTING = "display_setting"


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


DREAMVIEW_INTENTS = (
    DreamviewSwitch,
    DreamviewSaturation,
    DreamviewSample,
    DreamviewSound,
    DreamviewSameBrightness,
    DreamviewMemberBrightness,
    DreamviewMemberConnection,
)


@dataclass(frozen=True)
class SetRegister:
    register: RegisterName
    value: int


@dataclass(frozen=True)
class SetLightCount:
    count: int


@dataclass(frozen=True)
class SetOwn:
    """A setting whose meaning belongs to the lamp, with its values by name."""

    name: str
    values: Mapping[str, object]


@dataclass(frozen=True)
class PaintDiy:
    """A painted DIY body: zero-based segment groups sharing one fill, activated by `code`."""

    effect: int
    speed: int
    brightness: int
    background: Rgb
    background_brightness: int | None
    groups: tuple[tuple[Rgb, tuple[int, ...]], ...]
    code: int


@dataclass(frozen=True)
class PaletteDiy:
    """A palette DIY body: one family and style, or a combination of them, activated by `code`."""

    pairs: tuple[tuple[int, int], ...]
    speed: int
    palette: tuple[Rgb, ...]
    combined: bool
    code: int
    own_body: bytes | None = None  # built by the lamp's own palette


@dataclass(frozen=True)
class LayeredEffect:
    """Authored layers uploaded like a layered scene and activated through scene `code`."""

    layers: tuple[effect_bodies.Layer, ...]
    code: int
    scene: bool = False
    reply: LayeredReply = field(kw_only=True)


@dataclass(frozen=True)
class AuthoredUpload:
    kind: EffectName
    code: int
    payload: bytes


@dataclass(frozen=True)
class NativeEffect:
    body: OwnBody
    code: int
    family: int
    scene: bool = False  # the lamp's own scene, started as a scene; else authored content, started as its route says
    speeds: tuple[int, ...] = ()
    spatial: bool = False
    colour: int | None = None  # a hue turn, for the lamp's own scene


Uploaded = PaintDiy | PaletteDiy | LayeredEffect | NativeEffect | AuthoredUpload


@dataclass(frozen=True)
class Snapshot:
    """A complete static appearance for Effect Off."""

    appearance: Mapping[FieldKey, object]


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
    | SegmentBrightness
    | SegmentColourTemp
    | PartPower
    | RunAction
    | RemotePairing
    | Query
    | Scene
    | SceneGroups
    | SetSceneGroupLayout
    | MusicIntent
    | VideoIntent
    | AppearanceEdit
    | WhiteBalance
    | EdgeBrightness
    | BlankScreen
    | BlackBorder
    | VideoRegister
    | WholeRelativeBrightness
    | SetRegister
    | SetLightCount
    | SetOwn
    | DreamviewIntent
    | Uploaded
    | PutBack
)


type Saved = Callable[[Intent], Intent | None]


def _require(m: Resolved, setting: VideoSetting) -> None:
    if setting not in m.video_settings:
        raise ValueError(f"{m.sku} with this firmware does not support video {setting}")
