"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.product import Resolved
from ..models.status import InlineMusic
from ..models.vocab import (
    ACK,
    DEVICE_SWITCHES,
    HDR_POSITIONS,
    INLINE_VIDEO_ZONES,
    BlankScreenPolicy,
    EnclosureLight,
    Geometry,
    InlineVideoState,
    MusicCode,
    PartDialect,
    PictureStyle,
    Read,
    Register,
    SectionLayout,
    Start,
    VideoLayout,
    VideoSettings,
    VideoSubmode,
    WhiteBalanceScale,
    part_mask_bits,
)
from ..protocol.converters import PAIR_SIZE, PERCENT_MAX, temperature_tint
from ..protocol.frame import parse, schema_root
from ..protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    EARLY_UPLOAD_COMMAND,
    EARLY_UPLOAD_PREFIX,
    FRAME_SIZE,
    QUERY_PREFIX,
    REPORT_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
    BulkAssembly,
    early_uploads,
    uploads,
    word_indexed_uploads,
    xor_checksum,
)
from ..protocol.writers import projector, scene_groups, video_settings
from ..protocol.writers.standard_commands import CaptureRegion
from .unexpected import MODE_REPLY, explain, without_mode_record

# A named observation, optionally indexed by segment, part, zone or member.
type FieldKey = str | tuple[str, int]
type AckKey = tuple[str, int, int] | tuple[str, int, int, int]
type ReplyKey = tuple[str, int | str] | AckKey
WHITE_WITHOUT_TEMPERATURE = object()
REPORT = "report"  # the first part of a ReplyKey for what the lamp sends unasked
SCENE_ASSIGNMENTS = "scene_assignments"
BlankScreenDetection = video_settings.Video.BlankScreenDetection
# A mode the lamp named that its model cannot read: a mode like any other, so it replaces what was asked before.
UNKNOWN_MODE: tuple[str, None] = ("unknown", None)
COLOUR_FALLBACK = "colour_fallback"
CALIBRATION_COMPLETE = (REPORT, "white_balance_complete")
_VERSION_TRIM = "".join(map(chr, range(0x21)))


@dataclass(frozen=True)
class Ack:
    key: AckKey
    ok: bool
    template_ok: bool | None = None


@dataclass(frozen=True)
class InlineMusicObservation:
    sensitivity: int
    colour: tuple[int, int, int] | None
    complete: bool = True
    style: int | None = 0


@dataclass(frozen=True)
class Reply:
    key: ReplyKey
    fields: Mapping[FieldKey, object] = field(default_factory=dict)
    identity: Mapping[str, str] = field(default_factory=dict)  # keyed by the identity read
    inline_music: InlineMusicObservation | None = None  # observation detail, never a confirmation field
    display_only: Mapping[FieldKey, object] = field(default_factory=dict)
    output_counts: tuple[int, int] | None = None
    read_sections: int = 0


def decode(
    model: Resolved,
    frame: bytes,
    bulk: BulkAssembly | None = None,
    *,
    factory_geometry: Callable[[], Geometry] | None = None,
    read_sections: int | None = None,
) -> Ack | Reply | None:
    """None for anything the model's notify type does not accept, except that an unreadable mode reply still answers
    with an unknown mode."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1]:
        if bulk is not None and frame and frame[0] == BULK_PREFIX:
            bulk.reset()
        return None
    try:
        count = model.segments if read_sections is None else read_sections
        notify = parse(schema_root(model.schema).Notify, frame, count, model.status.segment_group_size)
    except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
        if bulk is not None and frame[0] == BULK_PREFIX:
            bulk.reset()
        # Reportable: the model has this mode reply but cannot read what it says.
        found = explain(model, frame) if frame.startswith(MODE_REPLY) else None
        return _unknown_mode() if found is not None and found.reportable else None
    if notify.header == BULK_PREFIX:
        return _decode_bulk(model, notify.body, bulk, factory_geometry)
    body = notify.body
    if notify.header == REPORT_PREFIX:
        key = (REPORT, int(body.report))
        report = getattr(body.report, "name", None)
        if report in ("physical_ic_count", "installed_light_count"):
            if report == "physical_ic_count" and not model.status.reports_light_count:
                return None
            geometry = factory_geometry() if factory_geometry is not None else model.geometry
            return _installed_lights(geometry, body.body.count, key)
        if (
            model.calibrate_white_balance
            and getattr(body.report, "name", None) == "detail"
            and getattr(body.body.kind, "name", None) == "white_balance_complete"
        ):
            return Reply(CALIBRATION_COMPLETE)
        return Reply(key, _report(model, body))
    if notify.header != QUERY_PREFIX:
        return Ack(
            _ack_key(model, notify.header, body.opcode, getattr(body, "module_setting", None)),
            bool(body.is_success),
            getattr(body, "template_success", None),
        )
    return _decode_query(model, body, factory_geometry)


def _decode_bulk(
    model: Resolved, body: Any, bulk: BulkAssembly | None, factory_geometry: Callable[[], Geometry] | None
) -> Reply | None:
    try:
        first = body.body if body.index == 0 else None
        data = (bulk if bulk is not None else BulkAssembly()).accept(
            body.index,
            first.payload if first is not None else body.body,
            first.frame_count if first is not None else 0,
            first.final_size if first is not None else 0,
        )
        if data is None:
            return None
        if presets := model.device_presets:
            records = presets.decode(data)
            if len(records) > presets.limit:
                return None
            return Reply((Read.LAMP_PRESETS.value, 0), {Read.LAMP_PRESETS.value: records})
        if Read.PROJECTOR_APPEARANCE in model.reads:
            return Reply((Read.BULK_STATUS.value, 0), dict(projector.observed(data).items()))
        if not (model.status.bulk or model.status.bulk_connect):
            return None
        payload_type = schema_root(model.schema).BulkPayload
        try:
            payload = parse(payload_type, data, model.segments, model.status.segment_group_size)
        except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
            # Only an unreadable mode record may be set aside: every other record must still parse.
            if (rest := without_mode_record(data)) is None:
                raise
            payload = parse(payload_type, rest, model.segments, model.status.segment_group_size)
            reply = _bulk_reply(model, payload, factory_geometry)
            return replace(reply, fields={**reply.fields, "mode": UNKNOWN_MODE})
        return _bulk_reply(model, payload, factory_geometry)
    except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
        return None


def is_static_mode(mode: object) -> bool:
    """Only a classified static mode establishes that the current appearance is static."""
    return isinstance(mode, tuple) and mode[0] == "static"


def _unknown_mode() -> Reply:
    return Reply((Read.COLOUR_MODE.value, 0), {"mode": UNKNOWN_MODE})


def _installed_lights(geometry: Geometry, count: int, key: ReplyKey) -> Reply | None:
    sections = geometry.sections
    most = (
        sections.max_lights or geometry.lights or sections.max_sections * sections.per_section
        if isinstance(sections, SectionLayout)
        else geometry.lights
    )
    reported = count
    limit = geometry.physical_limit or most
    if key[0] != REPORT:  # setup waits for an answer it asked for, so an odd one is made usable
        if count < 1:
            count = geometry.lights or 0
        elif limit is not None and count > limit and most is not None:
            count = most
    if count < 1 or (limit is not None and count > limit):
        return None
    domain = Read.PHYSICAL_IC_COUNT.value
    # Observed stays what the lamp said, so an adjusted count never confirms a calibration.
    counts: dict[FieldKey, object] = {domain: reported}
    if (strings := geometry.configured_strings) is not None:
        complete = count // strings.per_string
        counts[Read.CONFIGURED_STRINGS.value] = complete if complete in strings.counts else None
    return Reply(key, counts, identity={domain: str(count)})


def _projector_status(model: Resolved, data: Any) -> dict[FieldKey, object]:
    fields: dict[FieldKey, object] = {"power": bool(data.is_on), "bluetooth_speaker": data.bluetooth_speaker}
    for register in model.registers:
        if register is Register.LOCAL_SOUND:
            fields[register.value] = data.track
        elif register is Register.LOCAL_VOLUME:
            fields[register.value] = data.volume
        else:
            fields[register.value] = int(getattr(data, register.value))
    return fields


def _decode_query(model: Resolved, body: Any, factory_geometry: Callable[[], Geometry] | None) -> Reply | None:
    domain, data = body.domain.name, body.body
    match domain:
        case Read.POWER if isinstance(data, projector.Wire.Status):
            return Reply((domain, 0), _projector_status(model, data))
        case Read.POWER | "indexed_parts" if hasattr(data, "is_on"):
            return Reply((domain, 0), {"power": data.is_on == 1})
        case Read.BRIGHTNESS:
            return Reply((domain, 0), {"brightness": model.status.brightness_reply(data.percent)})
        case Read.COLOUR_MODE:
            return _colour_mode_reply(model, data)
        case Read.PROTOCOL_ID:
            return Reply((domain, 0), identity={domain: f"{data.protocol_type}/{data.protocol_code}"})
        case Read.HARDWARE if model.status.part_dialect is PartDialect.DEVICE_INFO and hasattr(data, "status"):
            return Reply((Read.PARTS.value, 0), _packed_switches(model, data.status))
        case Read.HARDWARE if model.video and model.video.enclosure and hasattr(data, "box_light"):
            return Reply(
                (Read.HDMI_BOX_LIGHT.value, 0),
                {Read.HDMI_BOX_LIGHT.value: _box_light(data.box_light, model.video.enclosure)},
            )
        case Read.FIRMWARE | Read.HARDWARE | Read.WIFI_FIRMWARE | Read.WIFI_HARDWARE:
            if (payload := getattr(data, "version_bytes", None)) is not None:
                text = _version_text(payload)
                return Reply((domain, 0), identity={domain: text} if text else {})
            if (reported := getattr(data, "text_bytes", None)) is not None:
                return Reply((domain, 0), identity={domain: _version_text(reported)})
            return Reply((domain, int(data.selector)))
        case Read.PHYSICAL_IC_COUNT:
            geometry = factory_geometry() if factory_geometry is not None else model.geometry
            reply = _installed_lights(geometry, data.count, (domain, 0))
            if reply and model.product.connection.output_section_defaults:
                return replace(
                    reply, output_counts=(data.first_count, data.second_count), read_sections=data.read_sections
                )
            return reply
        case Read.CONFIGURED_STRINGS if (layout := model.geometry.configured_strings) is not None:
            if data.count not in layout.counts:
                return None
            return Reply((domain, 0), {domain: data.count}, identity={domain: str(data.count)})
        case Read.SEGMENTS if Read.SEGMENTS in model.reads:
            return Reply((domain, data.group), _segment_fields(model, data))
        case Read.PARTS if model.status.part_mask_reply:
            return _parts_reply(model, data.mask, display_only=data.mask != data.wire_mask)
        case "source_parts" if model.status.part_dialect is PartDialect.SOURCE:
            return Reply((Read.PARTS.value, 0), _source_details(model, data))
        case "indexed_parts" if model.status.part_dialect in {PartDialect.INDEXED, PartDialect.INDEXED_PALETTE}:
            return Reply(
                (Read.PARTS.value, 0),
                {("part", part.enable): bool(data.parts[part.enable].enabled) for part in model.parts},
            )
        case "colour_segments" if Read.SEGMENTS in model.reads:
            colours = enumerate(data.colours, _first(data.group_size, data.group))
            return Reply((domain, data.group), {("colour", n): _rgb(colour) for n, colour in colours})
        case Read.STRIP_DIRECTION | Read.CAMERA_POSITION | Read.CURTAIN_DIRECTION if hasattr(data, "value"):
            return Reply((domain, 0), {domain: data.value})
        case Read.GRADUAL | "gradual_early":
            return Reply((domain, 0), {Read.GRADUAL.value: int(data.value == 1)})
        case Read.CURRENT_LIMIT if Read.CURRENT_LIMIT in model.reads:
            return Reply((domain, 0), {domain: int(data.value == 1)})
        case Read.LOGO if Read.LOGO in model.reads:
            return Reply((domain, 0), {domain: (_rgb(data.colour), data.brightness) if data.custom else "auto"})
        case Read.LOW_BLUE_LIGHT if Read.LOW_BLUE_LIGHT in model.reads:
            return Reply((domain, 0), {"low_blue_light_enabled": data.enabled == 1, "low_blue_light_level": data.blue})
        case Read.POWER_ON_BEHAVIOUR if Read.POWER_ON_BEHAVIOUR in model.reads:
            return Reply((domain, 0), {domain: int(data.state)})
        case Read.BRIGHTNESS_MODE if Read.BRIGHTNESS_MODE in model.reads:
            return Reply((domain, 0), {domain: data.value})
        case Read.SCENE_GROUPS:
            return _scene_group_layout(model, data)
        case Read.CAMERA_STATUS:
            return Reply((domain, 0), {domain: getattr(data.status, "name", CAMERA_UNKNOWN)})
        case "display_setting":
            return Reply((domain, int(data.setting)), _display_setting(model, data))
        case "dreamview_module":
            setting = _name(data.setting)
            key = (domain, int(data.setting))
            module = model.dreamview is not None and model.dreamview.module_addressed
            if setting == "same_brightness" or module:
                field = "dreamview" if setting == "switch" else f"dreamview_{setting}"
                return Reply(key, _dreamview_fields(field, data.body, module=module))
            return Reply(key)
        case _ if domain.startswith(Read.DREAMVIEW):
            return Reply((domain, 0), _dreamview_fields(domain, data))
        case Read.RELATIVE_BRIGHTNESS if model.video is not None:
            edge_fields: dict[FieldKey, object] = {domain: tuple(data.edges[: len(model.video.brightness_zones)])}
            if model.video.preserve_edge_pair:
                edge_fields["retained_edge_pair"] = data.retained_edge_pair
                edge_fields["edge_count"] = getattr(data, "num_edges", len(data.edges))
            return Reply((domain, 0), edge_fields)
    return Reply((domain, 0))


def _box_light(box: Any, enclosure: EnclosureLight) -> tuple[bool, int, bool, int]:
    automatic = box.manual == 0
    selection = box.selection if automatic or box.selection in enclosure.selections else enclosure.fallback
    return box.enabled == 1, max(enclosure.brightness.start, box.brightness), automatic, selection


def _version_text(reported: bytes) -> str:
    """Text up to the first zero byte; the reference never reads past it."""
    return reported.partition(b"\0")[0].decode("utf-8", errors="replace").strip(_VERSION_TRIM)


def _scene_group_layout(model: Resolved, data: Any) -> Reply | None:
    if not model.scene_groups_enabled or not isinstance(data, scene_groups.Wire.Geometry):
        return None
    domain = Read.SCENE_GROUPS.value
    return Reply((domain, 0), {domain: tuple(zip(data.lengths, data.reversed[: data.num_groups], strict=True))})


def _segment_fields(model: Resolved, data: Any) -> dict[FieldKey, object]:
    return _section_fields(data.segments, _first(model.status.page_size, data.group))


def _section_fields(segments: list[Any], first: int) -> dict[FieldKey, object]:
    fields: dict[FieldKey, object] = {}
    for n, record in enumerate(segments, first):
        fields["level", n], fields["colour", n] = record.brightness, _rgb(record.colour)
        if hasattr(record, "lower_colours"):
            colours = (_rgb(record.colour), *map(_rgb, record.lower_colours))
            fields["gradient", n] = colours if len(set(colours)) > 1 else None
    return fields


def _parts_reply(model: Resolved, mask: int, *, display_only: bool) -> Reply:
    try:
        allowed = part_mask_bits(model.parts)
    except ValueError:
        return Reply(("parts", 0))
    fields: dict[FieldKey, object] = (
        {("part", part.enable): bool(mask & (1 << part.enable)) for part in model.parts} if not mask & ~allowed else {}
    )
    if display_only:
        return Reply(("parts", 0), display_only=fields)
    return Reply(("parts", 0), fields)


def _packed_switches(model: Resolved, status: Any) -> dict[FieldKey, object]:
    return {
        "power": bool(status.is_on),
        **{("part", part.enable): bool(getattr(status, f"part_{part.enable}")) for part in model.parts},
    }


def _source_details(model: Resolved, data: Any) -> dict[FieldKey, object]:
    return {**_packed_switches(model, data.switches), **_source_appearance(model, data.appearance)}


def _source_appearance(model: Resolved, data: Any) -> dict[FieldKey, object]:
    bounds = model.status.source_kelvin_bounds
    return {
        ("ripple_speed", 1): data.ripple_speed if data.ripple_speed <= PERCENT_MAX else None,
        ("white_kelvin", 3): data.bottom_kelvin if bounds and bounds[0] <= data.bottom_kelvin <= bounds[1] else None,
        ("white_level", 3): data.bottom_level if 1 <= data.bottom_level <= PERCENT_MAX else None,
    }


def _device_switches(model: Resolved, status: Any) -> dict[FieldKey, object]:
    values = {register: getattr(status, register.value, None) for register in model.registers & DEVICE_SWITCHES}
    return {register.value: int(value) for register, value in values.items() if value is not None}


def _report(model: Resolved, body: Any) -> dict[FieldKey, object]:
    report = getattr(body.report, "name", None)
    if report == "detail" and hasattr(body.body, "projection_on"):
        return {"power": bool(body.body.projection_on)}
    if report == "projector_audio":
        audio = body.body
        if hasattr(audio, "volume"):
            return {"local_volume": audio.volume}
        return {
            "local_sound": audio.track,
            "local_sound_playback": int(audio.local_sound_playback),
            "bluetooth_speaker": audio.bluetooth_speaker,
        }
    if report == "detail" and hasattr(body.body, "switches") and not hasattr(body.body, "is_on"):
        switches = body.body.switches
        if model.status.part_dialect is None:  # an identity without its part switches still reports power
            return {"power": bool(switches.is_on)}
        return _packed_switches(model, switches)
    if report == "detail" and model.status.part_dialect is not None and hasattr(body.body, "is_on"):
        return _packed_switches(model, body.body)
    if report == Read.BRIGHTNESS:
        return {"brightness": model.status.brightness_reply(body.body.value)}
    if (
        report == "detail"
        and getattr(body.body.kind, "name", None) == "hdmi_input"
        and model.video
        and model.video.hdmi
    ):
        return {Read.HDMI_INPUT.value: body.body.body.port, "hdmi_connected": body.body.body.connected}
    if report == "detail" and getattr(body.body.kind, "name", None) == "light_status":
        status = body.body.body
        if hasattr(status, "part_0"):
            return _packed_switches(model, status)
        parts = getattr(status, "parts", ())
        fields: dict[FieldKey, object] = {"power": bool(status.is_on)}
        fields.update((("part", p.enable), bool(parts[p.enable].enabled)) for p in model.parts if p.enable < len(parts))
        return fields
    if report == "detail" and getattr(body.body.kind, "name", None) == "speaker_status":
        return _device_switches(model, body.body.body)
    if report == "members" and model.dreamview is not None and model.dreamview.enabled:
        return {"dreamview_members": tuple(body.body.connected)}
    if (
        report == Read.DREAMVIEW
        and model.dreamview is not None
        and model.dreamview.enabled
        and getattr(body.body.kind, "name", None) == "switch"
    ):
        return {"dreamview": body.body.is_on == 1 if model.dreamview.module_addressed else bool(body.body.is_on)}
    return {}


def _dreamview_fields(domain: str, data: Any, *, module: bool = False) -> dict[FieldKey, object]:
    """Map direct queries and module settings to the same DreamView reads."""
    match domain:
        case Read.DREAMVIEW | Read.DREAMVIEW_SAME_BRIGHTNESS:
            return {domain: data.value == 1 if module else bool(data.value)}
        case Read.DREAMVIEW_SATURATION:
            return {domain: data.value}
        case Read.DREAMVIEW_SAMPLE:
            return {domain: (_name(data.area), _name(data.content))}
        case Read.DREAMVIEW_SOUND:
            return {domain: (data.is_on == 1 if module else bool(data.is_on), data.softness)}
        case Read.DREAMVIEW_MEMBERS:
            return {domain: tuple(data.connected)}
        case Read.DREAMVIEW_BRIGHTNESS:
            return {domain: tuple(data.level)}
    return {}


def _name(value: Any) -> object:
    """An enum member's name; a value the schema does not name stays a number."""
    return getattr(value, "name", int(value))


def _first(width: int, group: int) -> int:
    """The 1-based segment a page starts with."""
    return (group - 1) * width + 1


CAMERA_UNKNOWN = "unknown"
_HDMI_WHOLE_SCREEN = 9
_VIDEO_SUBMODES = frozenset(VideoSubmode)
_MODE_NAMES = {
    "legacy_static": "static",
    "early_static": "static",
    "big_endian_static": "static",
    "whole_static": "static",
    "single_music": "music",
    "early_music": "music",
    "styled_music": "music",
    "masked_music": "music",
    "rhythm_flag_music": "music",
}


def _rgb(colour: Any) -> tuple[int, int, int]:
    return colour.red, colour.green, colour.blue


def _mode(model: Resolved, mode: Any, body: Any) -> tuple[str, int | None]:
    # A number the shared list does not name, or one it names but this lamp's schema does not describe.
    if (name := getattr(mode, "name", None)) is None or isinstance(body, bytes):
        return UNKNOWN_MODE
    fields = {
        "static": "kelvin",
        Start.SCENE: "legacy_scene_id" if model.status.legacy_scene_id else "scene_id",
        Start.DIY: "code",
        "music": "mode_id",
        "video": "source",
    }
    normalised = _MODE_NAMES.get(name, name)
    if name == "music_indicator":
        return "music", None
    value = fields.get(normalised)
    raw = getattr(body, value, None) if value else None  # a record may stop before it
    return normalised, None if raw is None else int(getattr(raw, "value", raw))


def _colour_mode_reply(model: Resolved, data: Any) -> Reply:
    if not model.status.remapped_mode and getattr(data, "remapped_only", False):
        return _unknown_mode()
    inline = model.status.inline_music
    mode, body = data.mode, data.mode_body
    if hasattr(type(body), "original_music"):
        original = model.music_spec and model.music_spec.start.name == "early_video_music"
        body = body.original_music if original else body.modern_music
    if inline is not None and getattr(mode, "name", None) == "music" and not isinstance(body, bytes):
        code, detail = _inline_music(inline, body)
        return Reply(
            (Read.COLOUR_MODE.value, 0),
            {"mode": ("music", code)},
            inline_music=detail,
        )
    if model.status.remapped_mode:
        try:
            body = getattr(body, "modern", body)
        except KaitaiStructError, EOFError:
            return _unknown_mode()
    if getattr(mode, "name", None) == Read.SCENE_GROUPS:
        if isinstance(body, bytes):
            return _unknown_mode()
        return Reply(
            (Read.COLOUR_MODE.value, 0),
            {"mode": (Read.SCENE_GROUPS.value, body.composite_id), SCENE_ASSIGNMENTS: tuple(body.codes)},
        )
    if (layout := model.status.mode_colour_layout) is not None and getattr(mode, "name", None) == "whole_static":
        try:
            body = getattr(body, layout.value)
        except KaitaiStructError, EOFError:
            return _unknown_mode()
        if getattr(data, "colour_only", False):
            return Reply(
                (Read.COLOUR_MODE.value, 0), {"mode": UNKNOWN_MODE}, display_only=_whole_colour(model, mode, body)
            )
    reported = _mode(model, mode, body)
    # These readers parse the colour but fall back to the colour page without confirming the mode.
    standard = schema_root("standard_status")
    if (
        mode == standard.ColourMode.early_static
        and isinstance(body, standard.StripStaticReply | standard.SignedKelvinReply)
    ) or (model.status.remapped_mode and data.selector == standard.ColourMode.early_static.value):
        reported = (COLOUR_FALLBACK, reported[1])
    fields: dict[FieldKey, object] = {"mode": reported, **_video_settings(model, data)}
    if hasattr(body, "gradual") and Read.GRADUAL in model.reads:
        fields[Read.GRADUAL.value] = int(body.gradual == 1)
    if hasattr(body, "unknown_retained"):
        fields["music_retained"] = body.unknown_retained
        fields["music_colour"] = _rgb(body.rgb) if body.has_rgb else None
    if model.status.mode_colour:
        fields.update(_whole_colour(model, mode, body))
        if reported == ("static", None) and getattr(mode, "name", None) == "big_endian_static":
            fields["colour", 1] = None
    if model.status.mode_pair_colour:
        fields.update(_pair_colour(model, data))
    if model.status.kelvin_bars:
        fields.update(_bar_kelvin(model, data))
    detail = _music_observation(
        body, inline_all=model.status.inline_all_music_colours and getattr(mode, "name", None) == "rhythm_flag_music"
    )
    return Reply((Read.COLOUR_MODE.value, 0), fields, inline_music=detail)


def _music_observation(body: Any, *, inline_all: bool = False) -> InlineMusicObservation | None:
    if hasattr(body, "reported_sensitivity"):
        style = getattr(body, "style", None)
        return InlineMusicObservation(
            body.reported_sensitivity, None, complete=False, style=None if style is None else int(style)
        )
    if getattr(body, "raw_sensitivity", None) is None or not any(
        hasattr(body, name) for name in ("uploaded", "has_colour_flag", "colour_flag", "has_fixed_colour", "has_rgb")
    ):
        return None
    colour = body.legacy_colour if inline_all and getattr(body, "uploaded", False) else body
    rgb = getattr(colour, "rgb", None)
    return InlineMusicObservation(
        body.sensitivity,
        _rgb(rgb) if rgb is not None else None,
        complete=rgb is not None or getattr(colour, "has_fixed_colour", None) == 0,
        style=getattr(body, "style", None),
    )


def _inline_music(inline: InlineMusic, body: Any) -> tuple[int, InlineMusicObservation | None]:
    code = int(body.code_or_flag)
    if inline is InlineMusic.SINGLE:
        colour = _rgb(body.single_rgb) if code else None
        return int(MusicCode.dynamic), InlineMusicObservation(body.sensitivity, colour)
    if inline is InlineMusic.STYLED_SENSITIVITY and code == MusicCode.rhythm:
        fixed = body.styled
        return code, InlineMusicObservation(body.sensitivity, _rgb(fixed.rgb) if fixed.enabled else None)
    if code in (MusicCode.bloom, MusicCode.shiny) and inline in (
        InlineMusic.STYLED_SENSITIVITY,
        InlineMusic.STANDARD_PALETTE,
    ):
        return code, InlineMusicObservation(body.sensitivity, None, complete=False)
    if inline is InlineMusic.DEVICE_STYLE:
        style = body.style
        code = int(MusicCode.dynamic if style == 0 else MusicCode.soft)
    else:
        style = code if inline is InlineMusic.STANDARD_PALETTE else 0
        if inline is not InlineMusic.STANDARD_PALETTE and code not in (MusicCode.dynamic, MusicCode.soft):
            return code, None
    if inline is InlineMusic.STYLED_SENSITIVITY:
        return code, InlineMusicObservation(body.sensitivity, None, complete=False)
    fixed = body.styled if inline in (InlineMusic.STYLED, InlineMusic.STYLED_CAPPED) else body.picker
    sensitivity = min(body.sensitivity, 99) if inline is InlineMusic.STYLED_CAPPED else body.sensitivity
    return code, InlineMusicObservation(sensitivity, _rgb(fixed.rgb) if fixed.enabled else None, style=style)


def _whole_colour(model: Resolved, mode: Any, body: Any) -> dict[FieldKey, object]:
    """A negative temperature selects companion RGB where present, otherwise direct RGB.
    A flagged companion instead identifies a temperature on the model's table."""
    name = getattr(mode, "name", None)
    if _MODE_NAMES.get(str(name), name) != "static" or model.segments != 1:
        return {}
    if (kelvin := getattr(body, "kelvin", 0)) < 0 and hasattr(body, "companion"):
        return {("colour", 1): _rgb(body.companion)}
    if kelvin > 0:
        return {("colour", 1): int(kelvin)}
    if getattr(body, "white_without_temperature", False):
        return {("colour", 1): WHITE_WITHOUT_TEMPERATURE}
    if getattr(body, "is_kelvin", 0):
        table = model.status.companion_kelvin
        found = table.kelvin_of(_rgb(body.companion)) if table is not None else None
        return {} if found is None else {("colour", 1): found}
    return {} if (rgb := getattr(body, "rgb", None)) is None else {("colour", 1): _rgb(rgb)}


def _pair_colour(model: Resolved, data: Any) -> dict[FieldKey, object]:
    if getattr(data.mode, "name", None) not in ("whole_static", "static") or model.segments != PAIR_SIZE:
        return {}
    sources = data.mode_body.legacy.sources
    fields: dict[FieldKey, object] = {}
    for n, source in enumerate(sources, 1):
        kelvin = int(source.kelvin)
        if not kelvin:
            fields["colour", n] = _rgb(source.rgb)
        else:
            fields["colour", n] = kelvin if temperature_tint(kelvin) is not None else None
    return fields


def _bar_kelvin(model: Resolved, data: Any) -> dict[FieldKey, object]:
    mode = getattr(data.mode, "name", None)
    if mode not in ("static", "whole_static"):
        return {}
    body = getattr(data.mode_body, "modern", data.mode_body)
    values = (body.left_kelvin, body.right_kelvin)
    fields: dict[FieldKey, object] = {("bar_kelvin", n): value for n, value in enumerate(values, 1)}
    for segments, value in zip(model.status.kelvin_bars, values, strict=True):
        if value > 0:
            fields.update((("colour", segment), value) for segment in segments)
    return fields


def _video_settings(model: Resolved, data: Any) -> dict[FieldKey, object]:
    body = data.mode_body
    if model.video is None or getattr(data.mode, "name", None) != "video" or isinstance(body, bytes):
        return {}
    if model.video.contract is not None:
        return {f"video_{name}": value for name, value in model.video.contract.observe(body).items()}
    if model.video.hdmi:
        hdmi: dict[FieldKey, object] = {
            "video_whole_screen": body.effect >= _HDMI_WHOLE_SCREEN,
            "video_sound_effects": body.sound_effects == 1,
            "video_softness": body.softness,
        }
        # An HDR lamp keeps saturation in a register of its own, but still expects this byte back unchanged.
        hdmi["video_mode_saturation" if model.video.hdmi_hdr else "video_saturation"] = body.saturation
        return hdmi
    if model.video.layout is not VideoLayout.STANDARD:
        normalised = model.video.layout is VideoLayout.PICTURE_CAPTURE_NORMALISED
        fields: dict[FieldKey, object] = {
            "video_saturation": min(PERCENT_MAX, max(1, int(body.saturation))),
            "video_sound_effects": body.sound_effects == 1,
            "video_softness": int(body.softness),
        }
        if model.video.layout is VideoLayout.FOUR_STYLE:
            fields["video_picture_style"] = PictureStyle(body.picture_style)
            fields["video_capture_raw"] = int(body.raw_picture_style)
            return fields
        raw = int(body.capture_region)
        fields["video_capture_raw"] = raw
        if normalised or raw in (CaptureRegion.part, CaptureRegion.all):
            fields["video_whole_screen"] = raw == CaptureRegion.all
        return fields
    if model.video.inline_zones:
        if not hasattr(body, "zones"):
            return {}
        zones = tuple(body.zones)
        if len(zones) != len(INLINE_VIDEO_ZONES):
            return {}
        return {
            "video_inline": InlineVideoState(
                VideoSubmode(body.submode) if body.submode in _VIDEO_SUBMODES else body.submode,
                int(body.source),
                min(PERCENT_MAX, max(1, body.saturation)),
                body.sound_effects == 1,
                min(99, max(0, body.softness)),
                (zones[0], zones[1], zones[2], zones[3]),
            )
        }
    return {f"video_{name}": type(default)(getattr(body, name)) for name, default in asdict(VideoSettings()).items()}


def _display_setting(model: Resolved, data: Any) -> dict[FieldKey, object]:
    payload, name = data.payload, getattr(data.setting, "name", None)
    scale = model.video.white_balance if model.video is not None else ()
    if model.video and model.video.hdmi:
        if name == "hdmi_blank_screen":
            return {Read.BLANK_SCREEN.value: (payload.is_on == 1, BlankScreenPolicy(1, payload.seconds, 0))}
        if name == Read.HDMI_INPUT:
            return {name: payload.port, "hdmi_connected": payload.connected}
        if name == Read.HDR_CALIBRATION:
            return {
                Read.VIDEO_SATURATION.value: payload.saturation,
                Read.COLOUR_CALIBRATION.value: tuple(payload.levels),
            }
        if name == Read.COLOUR_CALIBRATION:
            count = 4 if model.video.hdmi_hdr else 3
            return {name: tuple(payload.levels[:count])} if len(payload.levels) in {count, 4} else {}
    if name in model.reads:
        match name:
            case Read.WHITE_BALANCE_CALIBRATED:
                return {name: payload.calibrated == 1}
            case Read.HDR_CONTRAST:
                return {name: payload.position if payload.enabled and payload.position in HDR_POSITIONS else None}
            case Read.BLACK_BORDER:
                return {name: payload.is_on == 1}
            case Read.WHOLE_RELATIVE_BRIGHTNESS:
                return {name: payload.level}
            case Read.VIDEO_SENSITIVITY | Read.VIDEO_SATURATION if model.video and model.video.hdmi:
                return {name: payload.level}
    if (
        name == "white_balance_position"
        and scale is WhiteBalanceScale.DIRECT_POSITION
        and Read.WHITE_BALANCE in model.reads
    ):
        assert model.video is not None
        return {
            Read.WHITE_BALANCE.value: payload.position
            if payload.position in model.video.white_balance_positions
            else None
        }
    if name == Read.BLANK_SCREEN:
        low_brightness, same_tone = BlankScreenDetection.low_brightness, BlankScreenDetection.same_tone
        detection = low_brightness if payload.detection == low_brightness else same_tone
        policy = BlankScreenPolicy(int(detection), payload.low_brightness_seconds, payload.same_tone_seconds)
        return {name: (payload.is_on == 1, policy)}
    if name == Read.WHITE_BALANCE and model.video is not None and isinstance(scale, tuple):
        # Gains the lamp chose itself, or off the model's scale, have no position.
        current = payload.current
        gains = (current.red, current.blue)
        return {name: scale.index(gains) + 1 if current.manual and gains in scale else None}
    return {}


def _ack_key(model: Resolved, header: int, opcode: int, selector: int | None) -> AckKey:
    key = (ACK, header, opcode)
    if selector is not None and model.dreamview is not None and model.dreamview.module_addressed:
        return (*key, int(selector))
    return key


def reply_keys(model: Resolved, frames: list[bytes]) -> list[ReplyKey | None]:
    """The reply each frame should draw, matching `decode`; upload data frames draw none."""
    root = schema_root(model.schema)
    ends = {end: parse(root.UploadBody, envelope).subtype for end, envelope in uploads(frames)}
    word_indexed_ends = {
        end: parse(root.WordIndexedUploadBody, envelope).subtype for end, envelope in word_indexed_uploads(frames)
    }
    early_upload_ends = {end for end, _body in early_uploads(frames)}
    keys: list[ReplyKey | None] = []
    for position, frame in enumerate(frames):
        write = parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == BYTE_INDEX_UPLOAD_PREFIX:
            key = (ACK, BYTE_INDEX_UPLOAD_PREFIX, ends[position]) if position in ends else None
        elif write.header == WORD_INDEX_UPLOAD_PREFIX:
            key = (
                (ACK, WORD_INDEX_UPLOAD_PREFIX, word_indexed_ends[position]) if position in word_indexed_ends else None
            )
        elif write.header == EARLY_UPLOAD_PREFIX:
            key = (ACK, EARLY_UPLOAD_PREFIX, EARLY_UPLOAD_COMMAND) if position in early_upload_ends else None
        elif write.header == BULK_PREFIX:
            key = (Read.LAMP_PRESETS.value if model.device_presets else Read.BULK_STATUS.value, 0)
        elif write.header == QUERY_PREFIX:
            query = write.body
            domain = query.domain.name
            if domain == "source_parts" and model.status.part_dialect is PartDialect.SOURCE:
                domain = Read.PARTS.value
            if domain == "indexed_parts" and model.status.part_dialect is PartDialect.INDEXED:
                domain = Read.PARTS.value
            if domain == Read.HARDWARE and getattr(query.body, "light_status", False):
                if model.status.part_dialect is PartDialect.DEVICE_INFO:
                    domain = Read.PARTS.value
                elif model.video and model.video.hdmi:
                    domain = Read.HDMI_BOX_LIGHT.value
            key = (domain, int(getattr(query.body, "group", getattr(query.body, "setting", 0))))
        else:
            opcode = write.body.opcode
            selector = write.body.body.setting if opcode.name == "dreamview_module" else None
            key = _ack_key(model, write.header, int(opcode), selector)
        keys.append(key)
    return keys


def _bulk_fields(model: Resolved, name: str | None, body: Any) -> dict[FieldKey, object] | None:
    """None leaves an opaque record out of duplicate detection."""
    match name:
        case Read.POWER:
            return {"power": bool(body.is_on)}
        case "indexed_parts":
            return _packed_switches(model, body) if model.status.part_dialect is PartDialect.INDEXED_PALETTE else {}
        case "source_parts" if model.status.bulk_connect:
            if model.status.part_dialect is PartDialect.SOURCE:
                return _source_details(model, body)
            return {"power": bool(body.switches.is_on)}
        case Read.BRIGHTNESS:
            return {"brightness": model.status.brightness_reply(body.percent)}
        case Read.COLOUR_MODE:
            if (
                model.status.part_dialect is PartDialect.SOURCE
                and (appearance := getattr(body.mode_body, "appearance", None)) is not None
            ):
                return {"mode": _mode(model, body.mode, body.mode_body), **_source_appearance(model, appearance)}
            return {"mode": _mode(model, body.mode, body.mode_body), **_whole_colour(model, body.mode, body.mode_body)}
        case Read.SEGMENTS:
            return _segment_fields(model, body) if Read.SEGMENTS in model.reads else {}
        case Read.PARTS:
            if model.status.part_dialect is PartDialect.INDEXED_PALETTE:
                return {}
            return {
                ("part", p.enable): bool(body.parts[p.enable].enabled)
                for p in model.parts
                if p.enable < len(body.parts)
            }
        case Read.POWER_ON_BEHAVIOUR | Read.GRADUAL:
            if name not in model.reads:
                return {}
            return {name: int(body.value == 1) if name == Read.GRADUAL else int(body.state)}
    return None


def _bulk_records(model: Resolved, records: list[Any]) -> Iterable[Any]:
    minimum = model.status.minimum_page_lights
    if minimum is not None and any(
        getattr(record.domain, "name", None) == Read.PHYSICAL_IC_COUNT and record.body.count < minimum
        for record in records
    ):
        return (record for record in records if getattr(record.domain, "name", None) != Read.SEGMENTS)
    return records


def _bulk_reply(model: Resolved, payload: Any, factory_geometry: Callable[[], Geometry] | None) -> Reply:
    fields: dict[FieldKey, object] = {}
    identity: dict[str, str] = {}
    seen: set[tuple[int, int]] = set()
    chunks = bytearray()
    switches: dict[FieldKey, object] = {}
    music = None
    for record in _bulk_records(model, payload.records):
        name, body = getattr(record.domain, "name", None), record.body
        if name == "section_chunk":
            chunks.extend(body.payload)
            continue
        if name == Read.TOUCH_KEY:
            switches = _packed_switches(model, body)
            fields.update(_device_switches(model, body))
        elif name == Read.PHYSICAL_IC_COUNT and name in model.status.bulk_connect:
            geometry = factory_geometry() if factory_geometry is not None else model.geometry
            if installed := _installed_lights(geometry, body.count, (name, 0)):
                fields.update(installed.fields)
                identity.update(installed.identity)
        elif name == "device_info" and model.status.bulk_connect:
            if (controller := getattr(body.selector, "name", None)) in {"ble", "wifi"}:
                prefix = "wifi_" if controller == "wifi" else ""
                for kind in ("firmware", "hardware"):
                    version = getattr(body.detail, kind)
                    major, minor, patch = version.major, version.minor, version.patch
                    if (major or minor or patch) and min(major, minor, patch) >= 0:
                        identity[prefix + kind] = f"{major}.{minor:02d}.{patch:02d}"
        elif (detail := _bulk_fields(model, name, body)) is not None:
            if name == Read.COLOUR_MODE:
                music = _music_observation(body.mode_body)
            if "power" in fields and "power" in detail and fields["power"] != detail["power"]:
                raise ValueError("conflicting master power")
            fields.update(detail)
        else:
            continue
        position = body.group if name == Read.SEGMENTS else body.selector if name == "device_info" else 0
        key = (int(record.domain), position)
        if key in seen:
            raise ValueError("duplicate bulk record")
        seen.add(key)
    fields.update(switches)
    if chunks:
        try:
            packed = parse(schema_root(model.schema).PackedSections, bytes(chunks))
        except EOFError:
            pass  # An incomplete palette does not invalidate unrelated settings.
        else:
            if len(packed.segments) == model.segments:
                fields.update(_section_fields(packed.segments, 1))
    return Reply((Read.BULK_STATUS.value, 0), fields, identity=identity, inline_music=music)
