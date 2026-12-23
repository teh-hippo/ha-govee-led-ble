"""Plan command replies, expected state and confirmation reads without opening a connection."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from ..models.vocab import (
    ACK,
    BOUNDED_PICKER_WHOLE_COLOUR,
    EffectKind,
    Evidence,
    LayeredReply,
    Model,
    PartDialect,
    Read,
    Register,
)
from ..protocol.writers import projector, whole_colour
from . import intents, status
from .intents import Intent, Query
from .status import FieldKey, ReplyKey


@dataclass(frozen=True, slots=True)
class Operation:
    intent: Intent
    frames: tuple[bytes, ...] = ()
    keys: tuple[ReplyKey | None, ...] = ()
    upload_reply: LayeredReply = "status"
    projector_activation: bool = False

    @classmethod
    def from_frames(cls, m: Model, intent: Intent, frames: list[bytes]) -> Operation:
        projection = isinstance(intent, intents.AuthoredUpload) and intent.kind is EffectKind.PROJECTION
        reply: LayeredReply = "status"
        if isinstance(intent, intents.AuthoredUpload):
            reply = m.effects[intent.kind].upload_reply
        elif isinstance(intent, intents.LayeredEffect):
            reply = intent.reply
        activate = (
            projection
            or isinstance(intent, intents.InitialiseProjector | projector.SourceEdit)
            or (isinstance(intent, intents.Scene) and m.scenes is not None and m.scenes.projector_activation)
        )
        return cls(intent, tuple(frames), tuple(status.reply_keys(m, frames)), reply, activate)


def expected_state(m: Model, intent: Intent, steps: list[Operation]) -> dict[FieldKey, object]:
    """Later steps override earlier requests for the same field."""
    values = {key: value for op in steps for key, value in requested_fields(m, op.intent).items()}
    if isinstance(intent, intents.PutBack) and Read.COLOUR_MODE in m.reads:
        values["mode"] = ("static", None)
    return values


def indexed_power(m: Model, intent: Intent, value: Callable[[FieldKey], object]) -> dict[FieldKey, object]:
    """Additional switch state implied by a successful indexed command, using confirmed siblings only."""
    if m.status.part_dialect is not PartDialect.INDEXED:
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


def requested_fields(m: Model, intent: Intent) -> dict[FieldKey, object]:
    """The field values an intent requests, in the form replies report them."""
    cmd = m.commands
    every = range(1, m.segments + 1)
    match intent:
        case intents.Power(on):
            return {"power": on}
        case intents.Brightness(percent):
            return {"brightness": m.status.brightness_reply(cmd.brightness(percent))}
        case intents.Colour(rgb):
            kelvin = (
                whole_colour.bounded_picker_kelvin(rgb)
                if cmd.writers.static_colour is BOUNDED_PICKER_WHOLE_COLOUR
                else None
            )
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
                        fields["colour", n] = colour
            return fields
        case intents.SegmentBrightness(segments, percent):
            return {("level", n): percent for n in intents.brightness_segments(m, segments)}
        case intents.SegmentColourTemp(segments, kelvin):
            return {("colour", n): cmd.kelvin(kelvin)[0] for n in intents.kelvin_segments(m, segments)}
        case intents.RippleSpeed(speed):
            return {("ripple_speed", 1): speed}
        case intents.WhiteSource(kelvin, level):
            if kelvin is not None:
                return {("white_kelvin", 3): cmd.kelvin(kelvin)[0]}
            return {("white_level", 3): level}
        case intents.PartPower(key, on):
            return {("part", intents.lamp_part(m, key).enable): on}
        case intents.SetRegister(register, value):
            if register is Register.LOCAL_SOUND or (register is Register.LOCAL_SOUND_ENABLED and value):
                track = value if register is Register.LOCAL_SOUND else intents.first_sound(m)
                return {"local_sound": track, "local_sound_playback": 1, "local_sound_enabled": 1}
            return {register.value: value}
        case intents.SetLightCount(count):
            return {Read.PHYSICAL_IC_COUNT.value: count}
        case intents.SetLogo(colour, brightness):
            return {Read.LOGO.value: (colour, brightness) if colour is not None else "auto"}
        case intents.SetLowBlueLight(enabled, level):
            result: dict[FieldKey, object] = {"low_blue_light_enabled": enabled}
            if level is not None:
                result["low_blue_light_level"] = level
            return result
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
            | intents.HdmiSetting()
            | intents.HdrContrast()
            | intents.WholeRelativeBrightness()
        ):
            return intents.setting_fields(m, intent)
        case _ if isinstance(intent, intents.DREAMVIEW_INTENTS):
            return intents.setting_fields(m, intent)
    mode = intents.leaves(m, intent)
    return {} if mode is None else {"mode": mode}


def segment_pages(m: Model, segments: Iterable[int]) -> list[int]:
    size = m.status.page_size
    return sorted({(n - 1) // size + 1 for n in segments})


def confirmation_queries(m: Model, evidence: Evidence | None, values: Mapping[FieldKey, object]) -> list[Query]:
    """The reads that confirm a write, when a read does."""
    if evidence is None or evidence == ACK:
        return []
    if (evidence == Read.PARTS and "source_parts" in m.status.bulk_connect) or (
        evidence in {Read.SEGMENTS, Read.POWER_ON_BEHAVIOUR} and evidence in m.status.bulk_connect
    ):
        return [Query(Read.BULK_STATUS)]
    if evidence == Read.SEGMENTS and Read.SEGMENTS not in m.status.bulk:
        queries = [
            Query(Read.SEGMENTS, group)
            for group in segment_pages(m, (key[1] for key in values if isinstance(key, tuple)))
        ]
        return [Query(Read.COLOUR_MODE), *queries] if m.status.kelvin_bars else queries
    return [Query(evidence)]


def inline_control(intent: intents.VideoIntent) -> tuple[object, ...]:
    zones = tuple(i for i, value in enumerate(intent.inline_zones or ()) if value is not None)
    return (
        intents.VideoIntent,
        intent.whole_screen is not None or intent.submode is not None or intent.picture_style is not None,
        intent.saturation is not None,
        intent.sound_effects is not None,
        intent.softness is not None,
        zones,
        tuple(type(setting) for setting in intent.settings),
    )


def control(m: Model, intent: Intent) -> tuple[object, ...]:
    """Requests for the same control coalesce; RGB and Kelvin are one colour control."""
    match intent:
        case projector.SourceEdit(stars):
            return projector.SourceEdit, stars
        case (
            intents.SwapParts()
            | intents.CalibrateWhiteBalance()
            | intents.RefreshInstallation()
            | intents.InitialiseProjector()
        ):
            return (object(),)  # Each press is an action, not a replaceable setting.
        case intents.ColourTemp():
            return (intents.Colour,)
        case intents.SegmentColour(groups):
            return intents.SegmentColour, tuple(segments for segments, _rgb in groups)
        case intents.SegmentColourTemp(segments):
            return intents.SegmentColour, (intents.kelvin_segments(m, segments),)
        case intents.SegmentBrightness(segments):
            return intents.SegmentBrightness, intents.brightness_segments(m, segments)
        case intents.WhiteSource(kelvin):
            return intents.WhiteSource, kelvin is not None
        case intents.PartPower(key):
            return intents.PartPower, key
        case intents.MusicIntent(colour_target=target) if target is not None:
            return intents.MusicIntent, target
        case intents.SetRegister(register):
            return intents.SetRegister, register
    return (type(intent),)


def required_fields(m: Model, read: Read) -> frozenset[FieldKey]:
    """What a combined read must carry to count as answered."""
    if read is Read.TOUCH_KEY:
        return frozenset({read.value})
    if m.status.part_dialect is PartDialect.INDEXED_PALETTE and read is Read.PARTS:
        return frozenset(("part", part.enable) for part in m.parts)
    if m.status.bulk_connect or m.status.bulk_partial or not intents.combined_query(m, read):
        return frozenset()
    segments = {("colour", n) for n in range(1, m.segments + 1)} if Read.SEGMENTS in m.status.bulk else set()
    gradual = {Read.GRADUAL.value} if Read.GRADUAL in m.bulk_domains else set()
    if m.status.part_dialect is PartDialect.INDEXED_PALETTE:
        return frozenset({*segments, *(("part", part.enable) for part in m.parts)})
    return frozenset({"mode", *segments, *gradual})
