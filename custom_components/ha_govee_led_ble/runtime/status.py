"""Decode notifications with the model's own schema into normalised fields, and key replies to writes."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from kaitaistruct import KaitaiStructError

from ..models.dreamview import DreamView
from ..models.geometry import SectionLayout
from ..models.music_replies import InlineMusicObservation
from ..models.part_status import packed_switches
from ..models.product import Resolved
from ..models.put_back import BRIGHTNESS_NUMBER
from ..models.static_colour import StaticColour
from ..models.static_colour import rgb as _rgb
from ..models.status import EVERY_SECTION, SCHEMA_READS
from ..models.video import VIDEO_ZONES
from ..models.vocab import (
    ACK,
    BLACK,
    BlankScreenPolicy,
    Control,
    Geometry,
    Read,
    Register,
    SensorSpec,
    Start,
    part_mask_bits,
)
from ..protocol.frame import parse, schema_root
from ..protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    COUNTED_UPLOAD_COMMAND,
    COUNTED_UPLOAD_PREFIX,
    FRAME_SIZE,
    QUERY_PREFIX,
    REPORT_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
    BulkAssembly,
    counted_uploads,
    uploads,
    word_indexed_uploads,
    xor_checksum,
)
from ..protocol.writers import video_settings
from .identity import COUNT_FALLBACK
from .unexpected import MODE_REPLY, explain, without_mode_record

# A named observation, optionally indexed by segment, part, zone or member.
type FieldKey = str | tuple[str, int]
type AckKey = tuple[str, int, int] | tuple[str, int, int, int]
type ReplyKey = tuple[str, int | str] | AckKey
REPORT = "report"  # the first part of a ReplyKey for what the lamp sends unasked
SCENE_ASSIGNMENTS = "scene_assignments"
MUSIC_IN_FORCE = "music_in_force"
BlankScreenDetection = video_settings.Video.BlankScreenDetection
# A mode the lamp named that its model cannot read: a mode like any other, so it replaces what was asked before.
UNKNOWN_MODE: tuple[str, None] = ("unknown", None)
# A daylight schedule the lamp follows: named, but nothing Home Assistant can show or start.
DAY_SYNC: tuple[str, None] = ("day_sync", None)
COLOUR_FALLBACK = "colour_fallback"
_VERSION_TRIM = "".join(map(chr, range(0x21)))
_PAGES = (Read.SEGMENTS, "colour_segments")
_SECTION_SLOT = 4  # bytes: brightness, red, green and blue


@dataclass(frozen=True)
class Ack:
    key: AckKey
    ok: bool
    template_ok: bool | None = None


@dataclass(frozen=True)
class Reply:
    key: ReplyKey
    fields: Mapping[FieldKey, object] = field(default_factory=dict)
    identity: Mapping[str, str] = field(default_factory=dict)  # keyed by the identity read
    inline_music: InlineMusicObservation | None = None  # observation detail, never a confirmation field
    display_only: Mapping[FieldKey, object] = field(default_factory=dict)
    read_sections: int | None = None
    extra_section: bytes | None = None  # the frame, where its page fills a slot past those the lamp states


def unlit_as_black(model: Resolved, fields: Mapping[FieldKey, object]) -> dict[FieldKey, object]:
    """An unlit section is black, whether the lamp reports the colour it was sent or zeroes."""
    if (sections := model.sections) is None:
        return dict(fields)

    def shown(key: FieldKey, value: object) -> object:
        match key, value:
            case ("colour", _), _:
                return sections.shown(value)
            case ("gradient", _), tuple():  # one colour for each part of a bulb
                return tuple(map(sections.shown, value))
        return value

    return {key: shown(key, value) for key, value in fields.items()}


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
    event = _decode(model, frame, bulk, factory_geometry, read_sections)
    return replace(event, fields=unlit_as_black(model, event.fields)) if isinstance(event, Reply) else event


def _decode(
    model: Resolved,
    frame: bytes,
    bulk: BulkAssembly | None,
    factory_geometry: Callable[[], Geometry] | None,
    read_sections: int | None,
) -> Ack | Reply | None:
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
        if not model.status.reads_unasked:
            return None
        key = (REPORT, int(body.report))
        report = getattr(body.report, "name", None)
        if report in ("physical_ic_count", "installed_light_count"):
            if not model.status.reports_light_count:
                return None
            geometry = factory_geometry() if factory_geometry is not None else model.geometry
            return _installed_lights(geometry, body.body, key)
        if report == Read.REMOTE_PAIRING:
            remote = model.remote
            if remote is None:
                return None
            paired = remote.notice_paired(body.body.value)
            return Reply((REPORT, report), {} if paired is None else {report: paired})  # a failure changes nothing
        if done := next((each.name for each in model.actions if each.completion and each.completion.ended(body)), None):
            return Reply((REPORT, done))
        return Reply(key, _report(model, body) | _own_fields(model, report, body.body))
    if notify.header != QUERY_PREFIX:
        return Ack(
            _ack_key(model, notify.header, body.opcode, getattr(body, "module_setting", None)),
            bool(body.is_success),
            getattr(body, "template_success", None),
        )
    reply = _decode_query(model, body, factory_geometry)
    if reply and body.domain.name == Read.SEGMENTS and _has_extra_section(model, body.body):
        reply = replace(reply, extra_section=frame)
    if reply and (own := _own_fields(model, body.domain.name, body.body)):
        return replace(reply, fields={**reply.fields, **own})
    return reply


def decode_schema_reply(schema: str, frame: bytes) -> Reply | None:
    """A version or protocol ID reply, read before the lamp's rules are chosen; None for anything else."""
    if len(frame) != FRAME_SIZE or xor_checksum(frame[:-1]) != frame[-1] or frame[0] != QUERY_PREFIX:
        return None
    try:
        body = parse(schema_root(schema).Notify, frame, 0, 1).body
    except KaitaiStructError, EOFError, TypeError, UnicodeDecodeError, ValueError:
        return None
    domain = getattr(body.domain, "name", None)
    return _schema_reply(domain, body.body) if domain in SCHEMA_READS else None


def _schema_reply(domain: str, data: Any) -> Reply:
    if domain == Read.PROTOCOL_ID:
        return Reply((domain, 0), identity={domain: f"{data.protocol_type}/{data.protocol_code}"})
    if (payload := getattr(data, "version_bytes", None)) is not None:
        text = _version_text(payload)
        return Reply((domain, 0), identity={domain: text} if text else {})
    if (reported := getattr(data, "text_bytes", None)) is not None:
        return Reply((domain, 0), identity={domain: _version_text(reported)})
    return Reply((domain, int(data.selector)))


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
        if bulk is not None and (own := model.own.bulk_replies.get(bulk.command)):
            bulk.take()  # not a list of records, so nothing else may read it as one
            return Reply((own.read, 0), dict(own.decode(data)))
        if model.device_presets and model.device_presets.combined:
            return Reply((Read.LAMP_PRESETS.value, 0), {Read.LAMP_PRESETS.value: data})
        if model.appearance:
            return Reply((Read.BULK_STATUS.value, 0), dict(model.appearance.observe(data).items()))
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


def _installed_lights(geometry: Geometry, data: Any, key: ReplyKey) -> Reply | None:
    limit, odd_count = geometry.physical_limit, geometry.odd_count
    if limit is None or odd_count is None:  # the lamp's page never takes a count
        return None
    if getattr(data, "count_unreadable", False):
        # The count stays as it was; the lamp's rule stands in only while none is known.
        if key[0] == REPORT:
            return None
        return Reply(key, identity={COUNT_FALLBACK: str(odd_count(None, limit, geometry.lights or 0))})
    count: int = data.count
    usable = odd_count(count, limit, geometry.lights or 0)
    if key[0] == REPORT and usable not in (0, count):  # only setup waits for an answer
        return None
    count = usable
    domain = Read.PHYSICAL_IC_COUNT.value
    # Observed stays what the lamp said, so an adjusted count never confirms a calibration.
    counts: dict[FieldKey, object] = {domain: data.count}
    if (strings := geometry.configured_strings) is not None:
        complete = count // strings.per_string
        counts[Read.CONFIGURED_STRINGS.value] = complete if complete in strings.counts else None
    return Reply(key, counts, identity={domain: str(count)})


def _brightness(model: Resolved, number: int) -> dict[FieldKey, object]:
    """Overall brightness as it is shown, and as the lamp itself counts it."""
    return {"brightness": model.status.brightness_reply(number), BRIGHTNESS_NUMBER: number}


def _decode_query(model: Resolved, body: Any, factory_geometry: Callable[[], Geometry] | None) -> Reply | None:
    domain, data = body.domain.name, body.body
    match domain:
        case Read.POWER:
            return Reply((domain, 0), {"power": model.light.power_is_on(data.is_on)})
        case Read.BRIGHTNESS:
            return Reply((domain, 0), _brightness(model, data.percent))
        case Read.COLOUR_MODE:
            return _colour_mode_reply(model, data)
        case Read.REMOTE_PAIRING if model.remote:
            return Reply((domain, 0), {domain: model.remote.read_paired(data.value)})
        case Read.PROTOCOL_ID:
            return _schema_reply(domain, data)
        case _ if (switches := model.status.part_status.replies.get(domain, _no_switches)(model, data)) is not None:
            return Reply((Read.PARTS.value, 0), dict(switches))
        case Read.FIRMWARE | Read.HARDWARE | Read.WIFI_FIRMWARE | Read.WIFI_HARDWARE:
            return _schema_reply(domain, data)
        case Read.PHYSICAL_IC_COUNT:
            geometry = factory_geometry() if factory_geometry is not None else model.geometry
            reply = _installed_lights(geometry, data, (domain, 0))
            if reply and reply.fields and (sections := model.product.connection.sections_to_read) != EVERY_SECTION:
                return replace(reply, read_sections=sections.reported(data))
            return reply
        case Read.CONFIGURED_STRINGS if (layout := model.geometry.configured_strings) is not None:
            if not 1 <= data.count <= layout.reported_maximum:
                return None
            # A count the user cannot choose still says how many lights are fitted.
            chosen = data.count if data.count in layout.counts else None
            return Reply((domain, 0), {domain: chosen}, identity={domain: str(data.count)})
        case Read.SEGMENTS if Read.SEGMENTS in model.reads:
            return Reply((domain, 0), _segment_fields(model, data))
        case Read.PARTS if model.status.part_mask_reply:
            return _parts_reply(model, data.mask)
        case "colour_segments" if Read.SEGMENTS in model.reads:
            colours = enumerate(data.colours, _first(data.group_size, data.group))
            return Reply((domain, 0), {("colour", n): _rgb(colour) for n, colour in colours})
        case Read.GRADUAL | "gradual_14":
            return Reply((domain, 0), _switch_field(model, Register.GRADUAL, data.value))
        case Read.CURRENT_LIMIT:
            return Reply((domain, 0), _switch_field(model, Register.CURRENT_LIMIT, data.value))
        case Read.POWER_ON_BEHAVIOUR if Read.POWER_ON_BEHAVIOUR in model.reads:
            return Reply((domain, 0), {domain: int(data.state)})
        case Read.LAMP_PRESETS:
            return Reply((domain, int(data.group)), {domain: data})
        case "preset_count":
            return Reply((domain, 0), {Read.LAMP_PRESETS.value: data})
        case "preset_colours" | "preset_scenes":
            return Reply((domain, int(data.group)), {Read.LAMP_PRESETS.value: data})
        case Read.CAMERA_STATUS:
            camera = model.control_spec(Control.CAMERA_STATUS)
            assert isinstance(camera, SensorSpec)
            return Reply((domain, 0), {domain: getattr(data.status, "name", camera.unread)})
        case "display_setting":
            return Reply((domain, int(data.setting)), _display_setting(model, data))
        case "dreamview_module":
            key = (domain, int(data.setting))
            group = model.dreamview
            if group and (reading := group.commands.readings.get(getattr(data.setting, "name", ""))):
                return Reply(key, _dreamview_fields(group, reading, data.body))
            return Reply(key)
        case _ if domain.startswith(Read.DREAMVIEW) and model.dreamview:
            return Reply((domain, 0), _dreamview_fields(model.dreamview, domain, data))
        case Read.RELATIVE_BRIGHTNESS if model.video is not None:
            edge_fields: dict[FieldKey, object] = {domain: tuple(data.edges[: len(VIDEO_ZONES)])}
            if model.video.preserve_edge_pair:
                edge_fields["retained_edge_pair"] = data.retained_edge_pair
                edge_fields["edge_count"] = getattr(data, "num_edges", len(data.edges))
            return Reply((domain, 0), edge_fields)
        case _ if domain in model.setting_reads and hasattr(data, "value"):
            return Reply((domain, 0), {domain: data.value})
    return Reply((domain, 0))


def _switch_field(model: Resolved, register: Register, value: int) -> dict[FieldKey, object]:
    """What a reported switch means to the lamp; nothing where the lamp does not read that setting."""
    setting = model.setting(register)
    if setting is None or model.register_read(register) not in model.reads:
        return {}
    assert setting.is_on is not None
    return {register.value: int(setting.is_on(value))}


def _version_text(reported: bytes) -> str:
    """Text up to the first zero byte; the reference never reads past it."""
    return reported.partition(b"\0")[0].decode("utf-8", errors="replace").strip(_VERSION_TRIM)


def _segment_fields(model: Resolved, data: Any) -> dict[FieldKey, object]:
    fields: dict[FieldKey, object] = {}
    for n, record in enumerate(data.segments, _first(model.status.page_size, data.group)):
        fields["level", n], fields["colour", n] = record.brightness, _rgb(record.colour)
    return fields


def _has_extra_section(model: Resolved, page: Any) -> bool:
    """Whether a page fills a slot past those it is read by."""
    if model.status.segment_group_size is None:
        return False
    own_slots_left = model.status.segment_group_size - len(page.segments)
    return any(getattr(page, "unused", b"")[own_slots_left * _SECTION_SLOT :])


def left_empty_by(model: Resolved, size: int, fields: Mapping[FieldKey, object]) -> bool:
    """Whether the sections past the last page a lamp sending `size` has were all read, and as nothing."""
    pages = -(-model.segments // size)
    past = range(pages * model.status.page_size + 1, model.segments + 1)
    return bool(past) and all(fields.get(("level", n)) == 0 and fields.get(("colour", n)) == BLACK for n in past)


def _parts_reply(model: Resolved, mask: int) -> Reply:
    try:
        allowed = part_mask_bits(model.parts)
    except ValueError:
        return Reply(("parts", 0))
    fields: dict[FieldKey, object] = (
        {("part", part.enable): bool(mask & (1 << part.enable)) for part in model.parts} if not mask & ~allowed else {}
    )
    return Reply(("parts", 0), fields)


def _no_switches(_model: Resolved, _data: Any) -> None:
    return None


def _own_fields(model: Resolved, name: str | None, body: Any) -> dict[FieldKey, object]:
    """What the lamp itself reads from a reply."""
    own = model.own.replies.get(name) if name else None
    return dict(own(model, body)) if own else {}


def _report(model: Resolved, body: Any) -> dict[FieldKey, object]:
    report = getattr(body.report, "name", None)
    if report == "detail" and (switches := getattr(body.body, "switches", None)) is not None:
        return dict(packed_switches(model, switches))
    if report == Read.BRIGHTNESS:
        return _brightness(model, body.body.value)
    if report == "members" and model.dreamview:
        return {"dreamview_members": tuple(body.body.connected)}
    if report == Read.DREAMVIEW and model.dreamview and getattr(body.body.kind, "name", None) == "switch":
        return {"dreamview": model.dreamview.announced_is_on(body.body.is_on)}
    return {}


def _dreamview_fields(group: DreamView, domain: str, data: Any) -> dict[FieldKey, object]:
    """Map direct queries and module settings to the same DreamView reads."""
    match domain:
        case Read.DREAMVIEW:
            return {domain: group.is_on(data.value)}
        case Read.DREAMVIEW_SAME_BRIGHTNESS:
            return {domain: group.same_brightness_is_on(data.value)} if group.same_brightness_is_on else {}
        case Read.DREAMVIEW_SATURATION:
            return {domain: data.value}
        case Read.DREAMVIEW_SAMPLE:
            return {domain: (_name(data.area), _name(data.content))}
        case Read.DREAMVIEW_SOUND:
            return {domain: (group.is_on(data.is_on), data.softness)}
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


_MODE_NAMES = {
    "static_02": "static",
    "static_0b": "static",
    "big_endian_static": "static",
    "whole_static": "static",
    "single_music": "music",
    "music_0c": "music",
    "styled_music": "music",
    "masked_music": "music",
    "rhythm_flag_music": "music",
}


def _mode(mode: Any, body: Any) -> tuple[str, int | None]:
    if (name := getattr(mode, "name", None)) == DAY_SYNC[0]:
        return DAY_SYNC
    # A number the shared list does not name, or one it names but this lamp's schema does not describe.
    if name is None or isinstance(body, bytes):
        return UNKNOWN_MODE
    fields = {
        "static": "kelvin",
        Start.SCENE: "scene_id",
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
    if getattr(data, "selector", data.mode) in model.status.unused_modes:
        return _unknown_mode()
    mode, body = data.mode, data.mode_body
    if model.status.read_music and _names(mode, body, "music"):
        music = model.status.read_music(data)
        return Reply(
            (Read.COLOUR_MODE.value, 0), {"mode": ("music", music.mode), **music.fields}, inline_music=music.detail
        )
    if getattr(mode, "name", None) == Read.SCENE_GROUPS:
        if isinstance(body, bytes):
            return _unknown_mode()
        return Reply(
            (Read.COLOUR_MODE.value, 0),
            {"mode": (Read.SCENE_GROUPS.value, body.composite_id), SCENE_ASSIGNMENTS: tuple(body.codes)},
        )
    if model.static_colour and _names(mode, body, "static"):
        try:
            reply = _static_reply(model.static_colour, data)
        except KaitaiStructError, EOFError:
            return _unknown_mode()
        if hasattr(body, "gradual") and Read.GRADUAL in model.reads:
            return replace(reply, fields={**reply.fields, **_switch_field(model, Register.GRADUAL, body.gradual)})
        return reply
    reported = _mode(mode, body)
    fields: dict[FieldKey, object] = {"mode": reported, **_video_settings(model, data)}
    if hasattr(body, "gradual") and Read.GRADUAL in model.reads:
        fields |= _switch_field(model, Register.GRADUAL, body.gradual)
    return Reply((Read.COLOUR_MODE.value, 0), fields)


def _names(mode: Any, body: Any, kind: str) -> bool:
    name = getattr(mode, "name", None)
    return not isinstance(body, bytes) and _MODE_NAMES.get(str(name), name) == kind


def _static_reply(colour: StaticColour, data: Any) -> Reply:
    """What the lamp says its steady-colour reply means."""
    key = (Read.COLOUR_MODE.value, 0)
    found = colour.read(data)
    if found.shown_only:
        return Reply(key, {"mode": UNKNOWN_MODE}, display_only=found.fields)
    fields = {"mode": ("static" if found.confirms_mode else COLOUR_FALLBACK, found.kelvin), **found.fields}
    return Reply(key, fields)


def _video_settings(model: Resolved, data: Any) -> dict[FieldKey, object]:
    body = data.mode_body
    if model.video is None or getattr(data.mode, "name", None) != "video" or isinstance(body, bytes):
        return {}
    return {f"video_{name}": value for name, value in model.video.contract.observe(body).items()}


def _display_setting(model: Resolved, data: Any) -> dict[FieldKey, object]:
    payload, name = data.payload, getattr(data.setting, "name", None)
    balance = model.video.white_balance if model.video is not None else None
    if balance is not None and name == balance.setting:
        return {Read.WHITE_BALANCE.value: balance.observe(payload)}
    if name not in model.reads:
        return {}
    border, blank = (model.video.black_border, model.video.blank_screen) if model.video else (None, None)
    match name:
        case Read.BLACK_BORDER:
            return {name: border.is_on(payload.is_on)} if border else {}
        case Read.WHOLE_RELATIVE_BRIGHTNESS:
            return {name: payload.level}
        case Read.BLANK_SCREEN:
            low_brightness, same_tone = BlankScreenDetection.low_brightness, BlankScreenDetection.same_tone
            detection = low_brightness if payload.detection == low_brightness else same_tone
            policy = BlankScreenPolicy(int(detection), payload.low_brightness_seconds, payload.same_tone_seconds)
            return {name: (blank.is_on(payload.is_on), policy)} if blank else {}
    return {}


def _ack_key(model: Resolved, header: int, opcode: int, selector: int | None) -> AckKey:
    key = (ACK, header, opcode)
    if selector is not None and model.dreamview and model.dreamview.commands.ack_names_setting:
        return (*key, int(selector))
    return key


def reply_keys(model: Resolved, frames: list[bytes]) -> list[ReplyKey | None]:
    """The reply each frame should draw, matching `decode`; upload data frames draw none."""
    root = schema_root(model.schema)
    ends = {end: parse(root.UploadBody, envelope).subtype for end, envelope in uploads(frames)}
    word_indexed_ends = {
        end: parse(root.WordIndexedUploadBody, envelope).subtype for end, envelope in word_indexed_uploads(frames)
    }
    counted_upload_ends = {end for end, _body in counted_uploads(frames)}
    keys: list[ReplyKey | None] = []
    for position, frame in enumerate(frames):
        if frame[0] == BYTE_INDEX_UPLOAD_PREFIX:  # past 255 frames a data frame's index wraps to an opening one
            keys.append((ACK, BYTE_INDEX_UPLOAD_PREFIX, ends[position]) if position in ends else None)
            continue
        write = parse(root.Write, frame)
        key: ReplyKey | None = None
        if write.header == WORD_INDEX_UPLOAD_PREFIX:
            key = (
                (ACK, WORD_INDEX_UPLOAD_PREFIX, word_indexed_ends[position]) if position in word_indexed_ends else None
            )
        elif write.header == COUNTED_UPLOAD_PREFIX:
            key = (ACK, COUNTED_UPLOAD_PREFIX, COUNTED_UPLOAD_COMMAND) if position in counted_upload_ends else None
        elif write.header == BULK_PREFIX:
            presets = model.device_presets is not None and model.device_presets.combined
            own = model.own.bulk_replies.get(frame[1])
            key = (own.read if own else Read.LAMP_PRESETS.value if presets else Read.BULK_STATUS.value, 0)
        elif write.header == QUERY_PREFIX:
            query = write.body
            domain = query.domain.name
            light_status = domain == Read.HARDWARE and getattr(query.body, "light_status", False)
            if domain in model.status.part_status.replies and (domain != Read.HARDWARE or light_status):
                domain = Read.PARTS.value
            selected = "selector" if domain == Read.HARDWARE and light_status else "setting"
            # Like the reference, the next page reply answers a page query whichever page it carries.
            group = 0 if domain in _PAGES else getattr(query.body, "group", None)
            key = (domain, int(group if group is not None else getattr(query.body, selected, 0)))
        else:
            opcode = write.body.opcode
            selector = write.body.body.setting if opcode.name == "dreamview_module" else None
            key = _ack_key(model, write.header, int(opcode), selector)
        keys.append(key)
    return keys


def _bulk_fields(model: Resolved, name: str | None, body: Any) -> dict[FieldKey, object] | None:
    """None leaves an opaque record out of duplicate detection."""
    if name and (switches := model.status.part_status.combined.get(name)):
        return dict(switches(model, body) or {})
    match name:
        case Read.POWER:
            assert model.light.combined_power_is_on is not None
            return {"power": model.light.combined_power_is_on(body.is_on)}
        case Read.BRIGHTNESS:
            return _brightness(model, body.percent)
        case Read.COLOUR_MODE:
            if model.static_colour and _names(body.mode, body.mode_body, "static"):
                return dict(_static_reply(model.static_colour, body).fields)
            return {"mode": _mode(body.mode, body.mode_body)}
        case Read.SEGMENTS:
            return _segment_fields(model, body) if Read.SEGMENTS in model.reads else {}
        case Read.PARTS:
            return {
                ("part", p.enable): bool(body.parts[p.enable].enabled)
                for p in model.parts
                if p.enable < len(body.parts)
            }
        case Read.GRADUAL:
            return _switch_field(model, Register.GRADUAL, body.value) if name in model.reads else {}
        case Read.POWER_ON_BEHAVIOUR:
            return {name: int(body.state)} if name in model.reads else {}
    return None


def _bulk_records(geometry: Geometry, records: list[Any]) -> Iterable[Any]:
    """The records, less the section pages where the same reply's light count leaves no sections."""
    count = Read.PHYSICAL_IC_COUNT.value
    if isinstance(layout := geometry.sections, SectionLayout) and any(
        getattr(record.domain, "name", None) == count
        and (installed := _installed_lights(geometry, record.body, (count, 0)))
        and count in installed.identity
        and not layout.count(int(installed.identity[count]))
        for record in records
    ):
        return (record for record in records if getattr(record.domain, "name", None) != Read.SEGMENTS)
    return records


def _bulk_reply(model: Resolved, payload: Any, factory_geometry: Callable[[], Geometry] | None) -> Reply:
    fields: dict[FieldKey, object] = {}
    identity: dict[str, str] = {}
    seen: set[tuple[int, int]] = set()
    corrected: dict[FieldKey, object] = {}
    music = None
    geometry = factory_geometry() if factory_geometry is not None else model.geometry
    for record in _bulk_records(geometry, payload.records):
        name, body = getattr(record.domain, "name", None), record.body
        if name == Read.PHYSICAL_IC_COUNT and name in model.status.bulk_connect:
            if installed := _installed_lights(geometry, body, (name, 0)):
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
            if name == Read.COLOUR_MODE and model.status.read_music:
                music = model.status.read_music(body).detail
            if "power" in fields and "power" in detail and fields["power"] != detail["power"]:
                raise ValueError("conflicting master power")
            fields.update(detail | _own_fields(model, name, body))
        elif own := _own_fields(model, name, body):
            corrected.update(own)
        else:
            continue
        position = body.group if name == Read.SEGMENTS else body.selector if name == "device_info" else 0
        key = (int(record.domain), position)
        if key in seen:
            raise ValueError("duplicate bulk record")
        seen.add(key)
    fields.update(corrected)
    if model.own.gathered:
        fields.update(model.own.gathered(model, payload.records))
    return Reply((Read.BULK_STATUS.value, 0), fields, identity=identity, inline_music=music)
