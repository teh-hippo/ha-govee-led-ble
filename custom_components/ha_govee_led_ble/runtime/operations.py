"""Plan command replies, expected state and confirmation reads without opening a connection."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from ..models.appearance import SettingEdit, SourceEdit
from ..models.product import Resolved
from ..models.vocab import (
    ACK,
    Evidence,
    LayeredReply,
    Read,
    ReadName,
)
from . import intents, status
from .intents import Intent, Query
from .status import FieldKey, ReplyKey


@dataclass(frozen=True, slots=True)
class Operation:
    intent: Intent
    frames: tuple[bytes, ...] = ()
    keys: tuple[ReplyKey | None, ...] = ()
    upload_reply: LayeredReply | None = field(kw_only=True)  # None: not an upload
    confirm_start: bool = field(kw_only=True)

    @classmethod
    def from_frames(cls, m: Resolved, intent: Intent, frames: list[bytes]) -> Operation:
        authored = m.effects[intent.kind] if isinstance(intent, intents.AuthoredUpload) else None
        activate = (
            (authored is not None and authored.confirm_start)
            or isinstance(intent, SourceEdit | SettingEdit)
            or (isinstance(intent, intents.RunAction) and len(frames) > 1)
            or (isinstance(intent, intents.Scene) and m.scenes is not None and m.scenes.confirm_start)
        )
        return cls(
            intent,
            tuple(frames),
            tuple(status.reply_keys(m, frames)),
            upload_reply=_upload_reply(m, intent),
            confirm_start=activate,
        )


def _upload_reply(m: Resolved, intent: Intent) -> LayeredReply | None:
    """The form the lamp's declaration gives the acknowledgement of this request's upload; None: it uploads nothing."""
    match intent:
        case intents.LayeredEffect():
            return intent.reply
        case intents.AuthoredUpload() | intents.PaintDiy() | intents.PaletteDiy() | intents.NativeEffect(scene=False):
            kind = intents.effect_kind(intent)
            assert kind is not None
            return m.effects[kind].upload_reply
        case intents.Scene() | intents.SceneGroups() | intents.NativeEffect():
            assert m.scenes is not None
            return m.scenes.upload_reply
        case intents.MusicIntent():
            assert m.music is not None
            return m.music.upload_reply
        case SourceEdit() | SettingEdit():
            assert m.appearance is not None
            return m.appearance.upload_reply
    return None


def expected_state(m: Resolved, intent: Intent, steps: list[Operation]) -> dict[FieldKey, object]:
    """Later steps override earlier requests for the same field."""
    values = {key: value for op in steps for key, value in requested_fields(m, op.intent).items()}
    if isinstance(intent, intents.PutBack) and Read.COLOUR_MODE in m.reads:
        values["mode"] = ("static", None)
    return values


def left_effect(m: Resolved, intent: Intent, mode: object) -> dict[FieldKey, object]:
    """A confirmed static write leaves a running effect, known without reading the mode back."""
    left = intents.leaves(m, intent)
    if Read.COLOUR_MODE in m.reads and status.is_static_mode(left) and not status.is_static_mode(mode):
        return {"mode": left}
    return {}


def indexed_power(m: Resolved, intent: Intent, value: Callable[[FieldKey], object]) -> dict[FieldKey, object]:
    """Additional switch state implied by a successful indexed command, using confirmed siblings only."""
    if not m.status.part_status.individual:
        return {}
    if isinstance(intent, intents.Power):
        return {("part", part.enable): intent.on for part in m.parts}
    if isinstance(intent, intents.PartPower):
        heads = [intent.on if part.key == intent.key else value(("part", part.enable)) for part in m.parts]
        if True in heads:
            return {"power": True}
        if all(head is False for head in heads):
            return {"power": False}
    return {}


def requested_fields(m: Resolved, intent: Intent) -> dict[FieldKey, object]:
    """The field values an intent requests, in the form replies report them."""
    cmd = m.commands
    every = range(1, m.segments + 1)
    match intent:
        case intents.Power(on):
            return {"power": on}
        case intents.Brightness(percent):
            return {"brightness": m.status.brightness_reply(cmd.brightness(percent))}
        case intents.Colour(rgb):
            kelvin = m.settable_colour.white_of(rgb, m.segments)
            return {("colour", n): rgb if kelvin is None else kelvin for n in every}
        case intents.ColourTemp(kelvin):
            return {("colour", n): cmd.kelvin(kelvin)[0] for n in every}
        case intents.SegmentColour(groups):
            fields: dict[FieldKey, object] = {}
            for segments, colour in groups:
                for n in segments:
                    if isinstance(colour[0], tuple):
                        fields["colour", n], fields["gradient", n] = colour[0], colour
                    else:
                        kelvin = m.settable_colour.white_of(colour, len(set(segments)))
                        fields["colour", n] = colour if kelvin is None else kelvin
            return fields
        case intents.SegmentBrightness(segments, percent):
            return {("level", n): percent for n in intents.brightness_segments(m, segments)}
        case intents.SegmentColourTemp(segments, kelvin):
            return {("colour", n): cmd.kelvin(kelvin)[0] for n in intents.kelvin_segments(m, segments)}
        case intents.SetOwn():
            return dict(intents.own_setting(m, intent).shows(m, intent.values))
        case intents.PartPower(key, on):
            return {("part", intents.lamp_part(m, key).enable): on}
        case intents.SetRegister(register, value):
            setting = m.setting(register)
            return {register: value, **(setting.shows(value) if setting and setting.shows else {})}
        case intents.SetLightCount(count):
            return {Read.PHYSICAL_IC_COUNT.value: count}
        case intents.VideoIntent() if m.video is not None:
            return {"mode": intents.leaves(m, intent), **intents.setting_fields(m, intent)}
        case intents.SceneGroups() if m.scene_groups:
            return {"mode": intents.leaves(m, intent), status.SCENE_ASSIGNMENTS: intents.group_codes(m, intent)}
        case intents.SceneGroups():
            return {}
        case intents.SetSceneGroupLayout(groups=groups):
            return {Read.SCENE_GROUPS.value: groups}
        case (
            intents.WhiteBalance()
            | intents.EdgeBrightness()
            | intents.BlankScreen()
            | intents.BlackBorder()
            | intents.VideoRegister()
            | intents.WholeRelativeBrightness()
        ):
            return intents.setting_fields(m, intent)
        case _ if isinstance(intent, intents.DREAMVIEW_INTENTS):
            return intents.setting_fields(m, intent)
    mode = intents.leaves(m, intent)
    return {} if mode is None else {"mode": mode}


def segment_pages(m: Resolved, segments: Iterable[int]) -> list[int]:
    size = m.status.page_size
    return sorted({(n - 1) // size + 1 for n in segments})


def confirmation_queries(m: Resolved, evidence: Evidence | None, values: Mapping[FieldKey, object]) -> list[Query]:
    """The reads that confirm a write, when a read does."""
    if evidence is None or evidence == ACK:
        return []
    if (evidence == Read.PARTS and not m.status.part_status.combined.keys().isdisjoint(m.status.bulk_connect)) or (
        evidence in {Read.SEGMENTS, Read.POWER_ON_BEHAVIOUR} and evidence in m.status.bulk_connect
    ):
        return [Query(Read.BULK_STATUS)]
    if evidence == Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
        queries = [
            Query(Read.SEGMENTS, group)
            for group in segment_pages(m, (key[1] for key in values if isinstance(key, tuple)))
        ]
        return [Query(Read.COLOUR_MODE), *queries] if m.white_bars else queries
    return [Query(evidence)]


def fresh_video_control(intent: intents.VideoIntent) -> tuple[object, ...]:
    zones = tuple(i for i, value in enumerate(intent.zones or ()) if value is not None)
    return (
        intents.VideoIntent,
        intent.whole_screen is not None or intent.capture is not None,
        intent.saturation is not None,
        intent.sound_effects is not None,
        intent.softness is not None,
        zones,
        tuple(type(setting) for setting in intent.settings),
    )


def control(m: Resolved, intent: Intent) -> tuple[object, ...]:
    """Requests for the same control coalesce; RGB and Kelvin are one colour control."""
    match intent:
        case SourceEdit() | SettingEdit() | intents.RunAction():
            return (object(),)  # Actions and partial edits must run in submission order.
        case intents.ColourTemp():
            return (intents.Colour,)
        case intents.SegmentColour(groups):
            return intents.SegmentColour, tuple(segments for segments, _rgb in groups)
        case intents.SegmentColourTemp(segments):
            return intents.SegmentColour, (intents.kelvin_segments(m, segments),)
        case intents.SegmentBrightness(segments):
            return intents.SegmentBrightness, intents.brightness_segments(m, segments)
        case intents.SetOwn(name):
            return intents.SetOwn, name
        case intents.PartPower(key):
            return intents.PartPower, key
        case intents.MusicIntent(colour_target=target) if target is not None:
            return intents.MusicIntent, target
        case intents.SetRegister(register):
            return intents.SetRegister, register
    return (type(intent),)


def required_fields(m: Resolved, read: ReadName) -> frozenset[FieldKey]:
    """What a combined read must carry to count as answered."""
    if read == Read.PARTS and read in m.own.queries:
        return frozenset(("part", part.enable) for part in m.parts)
    if m.status.bulk_connect or m.status.bulk_partial or not intents.combined_query(m, read):
        return frozenset()
    segments = {("colour", n) for n in range(1, m.segments + 1)} if Read.SEGMENTS in m.status.bulk else set()
    gradual = {Read.GRADUAL.value} if Read.GRADUAL in m.bulk_domains else set()
    return frozenset({"mode", *segments, *gradual})
