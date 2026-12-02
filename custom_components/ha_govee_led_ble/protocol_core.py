"""Kaitai root types and the framing helpers shared by every grammar adapter."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, cast

from kaitaistruct import ConsistencyError, KaitaiStream, KaitaiStructError, ReadWriteKaitaiStruct

from .protocol_imports import load_generated_class
from .transport import (
    A3_CHUNK_SIZE,
    xor_checksum,
)

CommandWrite = load_generated_class("command_write", "CommandWrite")
H1ab2CommandWrite = load_generated_class("h1ab2_command_write", "H1ab2CommandWrite")
H1ab2StatusReply = load_generated_class("h1ab2_status_reply", "H1ab2StatusReply")
H1ab2Settings = load_generated_class("h1ab2_settings", "H1ab2Settings")
H1ab2MusicWrite = load_generated_class("h1ab2_music_write", "H1ab2MusicWrite")
H1ab2PaintBody = load_generated_class("h1ab2_paint_body", "H1ab2PaintBody")
H1ab2DiyBody = load_generated_class("h1ab2_diy_body", "H1ab2DiyBody")
H6093Projector = load_generated_class("h6093_projector", "H6093Projector")
H6093StatusReply = load_generated_class("h6093_status_reply", "H6093StatusReply")

H705aCommandWrite = load_generated_class("h705a_command_write", "H705aCommandWrite")
H705aStatusQuery = load_generated_class("h705a_status_query", "H705aStatusQuery")
H705aStatusReply = load_generated_class("h705a_status_reply", "H705aStatusReply")
H705aMusicWrite = load_generated_class("h705a_music_write", "H705aMusicWrite")
H705aMusicBody = load_generated_class("h705a_music_body", "H705aMusicBody")

H60b2Control = load_generated_class("h60b2_control", "H60b2Control")
H60b2StatusReply = load_generated_class("h60b2_status_reply", "H60b2StatusReply")
H60b2MusicBody = load_generated_class("h60b2_music_body", "H60b2MusicBody")
H60b2DiyBody = load_generated_class("h60b2_diy_body", "H60b2DiyBody")
H60b2MusicWrite = load_generated_class("h60b2_music_write", "H60b2MusicWrite")
H60b2EffectUpload = load_generated_class("h60b2_effect_upload", "H60b2EffectUpload")

H60b0CommandWrite = load_generated_class("h60b0_command_write", "H60b0CommandWrite")
H60b0CommandAck = load_generated_class("h60b0_command_ack", "H60b0CommandAck")
H60b0EffectUpload = load_generated_class("h60b0_effect_upload", "H60b0EffectUpload")
H60b0StatusQuery = load_generated_class("h60b0_status_query", "H60b0StatusQuery")
H60b0StatusReply = load_generated_class("h60b0_status_reply", "H60b0StatusReply")

H61f5ExtendedStaticWrite = load_generated_class("h61f5_extended_static_write", "H61f5ExtendedStaticWrite")
H612aExtendedStaticWrite = load_generated_class("h612a_extended_static_write", "H612aExtendedStaticWrite")
H612aSettings = load_generated_class("h612a_settings", "H612aSettings")
H612aStatusReply = load_generated_class("h612a_status_reply", "H612aStatusReply")

H1771CommandWrite = load_generated_class("h1771_command_write", "H1771CommandWrite")
H1771Bulk = load_generated_class("h1771_bulk", "H1771Bulk")
H1771MusicBody = load_generated_class("h1771_music_body", "H1771MusicBody")
H1771MusicAck = load_generated_class("h1771_music_ack", "H1771MusicAck")
H1771DiyBody = load_generated_class("h1771_diy_body", "H1771DiyBody")
H1771EffectUpload = load_generated_class("h1771_effect_upload", "H1771EffectUpload")
H1771StatusQuery = load_generated_class("h1771_status_query", "H1771StatusQuery")
H1771StatusReply = load_generated_class("h1771_status_reply", "H1771StatusReply")


H6099CommandWrite = load_generated_class("h6099_command_write", "H6099CommandWrite")


H6099StatusQuery = load_generated_class("h6099_status_query", "H6099StatusQuery")


H6099StatusReply = load_generated_class("h6099_status_reply", "H6099StatusReply")
H8604MusicWrite = load_generated_class("h8604_music_write", "H8604MusicWrite")
H8604StatusReply = load_generated_class("h8604_status_reply", "H8604StatusReply")
H8604Settings = load_generated_class("h8604_settings", "H8604Settings")
H8604VideoSettings = load_generated_class("h8604_video_settings", "H8604VideoSettings")
H605cStatusReply = load_generated_class("h605c_status_reply", "H605cStatusReply")
H605cVideoCommand = load_generated_class("h605c_video_command", "H605cVideoCommand")
H605cVideoSettings = load_generated_class("h605c_video_settings", "H605cVideoSettings")
H6097StatusReply = load_generated_class("h6097_status_reply", "H6097StatusReply")
H6097Control = load_generated_class("h6097_control", "H6097Control")
H7025Control = load_generated_class("h7025_control", "H7025Control")
H6097MusicWrite = load_generated_class("h6097_music_write", "H6097MusicWrite")


H6099EffectUpload = load_generated_class("h6099_effect_upload", "H6099EffectUpload")


H6099CommandAck = load_generated_class("h6099_command_ack", "H6099CommandAck")


H617aCommandAck = load_generated_class("h617a_command_ack", "H617aCommandAck")


H617aControlPayload = load_generated_class("h617a_control_payload", "H617aControlPayload")

H6022MusicBody = load_generated_class("h6022_music_body", "H6022MusicBody")
H6022MusicWrite = load_generated_class("h6022_music_write", "H6022MusicWrite")

H6199CommandWrite = load_generated_class("h6199_command_write", "H6199CommandWrite")


H6199Pact1WireWrite = load_generated_class("h6199_pact1_wire_write", "H6199Pact1WireWrite")


H6199Pact1StatusReply = load_generated_class("h6199_pact1_status_reply", "H6199Pact1StatusReply")


H6179CommandWrite = load_generated_class("h6179_command_write", "H6179CommandWrite")


H6179DiyBody = load_generated_class("h6179_diy_body", "H6179DiyBody")

H6181CommandWrite = load_generated_class("h6181_command_write", "H6181CommandWrite")
H6181CommandAck = load_generated_class("h6181_command_ack", "H6181CommandAck")
H6181MusicBody = load_generated_class("h6181_music_body", "H6181MusicBody")
H6181StatusQuery = load_generated_class("h6181_status_query", "H6181StatusQuery")
H6181StatusReply = load_generated_class("h6181_status_reply", "H6181StatusReply")
H6181DiyBody = load_generated_class("h6181_diy_body", "H6181DiyBody")
H6181ModernStatusReply = load_generated_class("h6181_modern_status_reply", "H6181ModernStatusReply")
H6159WireWrite = load_generated_class("h6159_wire_write", "H6159WireWrite")
H6159StatusReply = load_generated_class("h6159_status_reply", "H6159StatusReply")
H6139StatusReply = load_generated_class("h6139_status_reply", "H6139StatusReply")
H6182StatusReply = load_generated_class("h6182_status_reply", "H6182StatusReply")
H6182ModernStatusReply = load_generated_class("h6182_modern_status_reply", "H6182ModernStatusReply")


H6199CommandAck = load_generated_class("h6199_command_ack", "H6199CommandAck")


H6199ControlPayload = load_generated_class("h6199_control_payload", "H6199ControlPayload")


H6199DiySelector = load_generated_class("h6199_diy_selector", "H6199DiySelector")


H6199EffectUpload = load_generated_class("h6199_effect_upload", "H6199EffectUpload")


StatusQuery = load_generated_class("status_query", "StatusQuery")


H6199StatusQuery = load_generated_class("h6199_status_query", "H6199StatusQuery")


H6179StatusQuery = load_generated_class("h6179_status_query", "H6179StatusQuery")


GoveeShared = load_generated_class("govee_shared", "GoveeShared")


GoveeCommon = load_generated_class("govee_common", "GoveeCommon")


StatusReply = load_generated_class("status_reply", "StatusReply")


H6102WireWrite = load_generated_class("h6102_wire_write", "H6102WireWrite")

H6117WireWrite = load_generated_class("h6117_wire_write", "H6117WireWrite")
H6127WireWrite = load_generated_class("h6127_wire_write", "H6127WireWrite")
H6127LegacyStatusReply = load_generated_class("h6127_legacy_status_reply", "H6127LegacyStatusReply")
H6127StatusReply = load_generated_class("h6127_status_reply", "H6127StatusReply")
H6127IntermediateStatusReply = load_generated_class("h6127_intermediate_status_reply", "H6127IntermediateStatusReply")
H6117StatusReply = load_generated_class("h6117_status_reply", "H6117StatusReply")
H6117LegacyStatusReply = load_generated_class("h6117_legacy_status_reply", "H6117LegacyStatusReply")

H66a0StatusReply = load_generated_class("h66a0_status_reply", "H66a0StatusReply")


H6199StatusReply = load_generated_class("h6199_status_reply", "H6199StatusReply")


H6179StatusReply = load_generated_class("h6179_status_reply", "H6179StatusReply")


H7020CommandWrite = load_generated_class("h7020_command_write", "H7020CommandWrite")


H7020StatusQuery = load_generated_class("h7020_status_query", "H7020StatusQuery")


H7020StatusReply = load_generated_class("h7020_status_reply", "H7020StatusReply")


H6102StatusReply = load_generated_class("h6102_status_reply", "H6102StatusReply")


H617cStatusReply = load_generated_class("h617c_status_reply", "H617cStatusReply")
H6022StatusReply = load_generated_class("h6022_status_reply", "H6022StatusReply")
H6020StatusReply = load_generated_class("h6020_status_reply", "H6020StatusReply")
H6020SceneBody = load_generated_class("h6020_scene_body", "H6020SceneBody")
H6022SceneBody = load_generated_class("h6022_scene_body", "H6022SceneBody")
H6022EffectUpload = load_generated_class("h6022_effect_upload", "H6022EffectUpload")


H600aCommandWrite = load_generated_class("h600a_command_write", "H600aCommandWrite")

H600aStatusReply = load_generated_class("h600a_status_reply", "H600aStatusReply")

H600aCommandAck = load_generated_class("h600a_command_ack", "H600aCommandAck")

H601cCommandWrite = load_generated_class("h601c_command_write", "H601cCommandWrite")


H601cStatusReply = load_generated_class("h601c_status_reply", "H601cStatusReply")


H60a1StatusReply = load_generated_class("h60a1_status_reply", "H60a1StatusReply")


H60a6StatusReply = load_generated_class("h60a6_status_reply", "H60a6StatusReply")


H60aBulk = load_generated_class("h60a_bulk", "H60aBulk")


H60a6Control = load_generated_class("h60a6_control", "H60a6Control")


H60a6LegacyWrite = load_generated_class("h60a6_legacy_write", "H60a6LegacyWrite")


H60a6EffectFrame = load_generated_class("h60a6_effect_frame", "H60a6EffectFrame")


H60a6CommandAck = load_generated_class("h60a6_command_ack", "H60a6CommandAck")


H60a6DiyBody = load_generated_class("h60a6_diy_body", "H60a6DiyBody")


H60a6PaintBody = load_generated_class("h60a6_paint_body", "H60a6PaintBody")


DiyType03 = load_generated_class("diy_type03", "DiyType03")


DiyType04 = load_generated_class("diy_type04", "DiyType04")


SceneBody = load_generated_class("scene_body", "SceneBody")


SceneType1Body = load_generated_class("scene_type1_body", "SceneType1Body")


WorkshopBody = load_generated_class("workshop_body", "WorkshopBody")


MusicBody = load_generated_class("music_body", "MusicBody")


H6076MusicAck = load_generated_class("h6076_music_ack", "H6076MusicAck")


H6076MusicBody = load_generated_class("h6076_music_body", "H6076MusicBody")


H6076MusicWrite = load_generated_class("h6076_music_write", "H6076MusicWrite")


H6076StatusReply = load_generated_class("h6076_status_reply", "H6076StatusReply")


H7025MusicBody = load_generated_class("h7025_music_body", "H7025MusicBody")


H7025MusicWrite = load_generated_class("h7025_music_write", "H7025MusicWrite")


H7025DiyBody = load_generated_class("h7025_diy_body", "H7025DiyBody")


H66a0MusicWrite = load_generated_class("h66a0_music_write", "H66a0MusicWrite")


H1a42MusicWrite = load_generated_class("h1a42_music_write", "H1a42MusicWrite")


H1a42StatusReply = load_generated_class("h1a42_status_reply", "H1a42StatusReply")
H1a43StatusReply = load_generated_class("h1a43_status_reply", "H1a43StatusReply")


H61f5MusicWrite = load_generated_class("h61f5_music_write", "H61f5MusicWrite")


H61f5StatusReply = load_generated_class("h61f5_status_reply", "H61f5StatusReply")


H7025StatusReply = load_generated_class("h7025_status_reply", "H7025StatusReply")


H6102LegacyStatusReply = load_generated_class("h6102_legacy_status_reply", "H6102LegacyStatusReply")


H6102IntermediateStatusReply = load_generated_class("h6102_intermediate_status_reply", "H6102IntermediateStatusReply")


H6125StatusReply = load_generated_class("h6125_status_reply", "H6125StatusReply")


H6125ModernStatusReply = load_generated_class("h6125_modern_status_reply", "H6125ModernStatusReply")


H6125IntermediateStatusReply = load_generated_class("h6125_intermediate_status_reply", "H6125IntermediateStatusReply")


H6125CommandAck = load_generated_class("h6125_command_ack", "H6125CommandAck")


H6125LegacyStatusReply = load_generated_class("h6125_legacy_status_reply", "H6125LegacyStatusReply")


H6125LegacySegmentQuery = load_generated_class("h6125_legacy_segment_query", "H6125LegacySegmentQuery")


H6125WireWrite = load_generated_class("h6125_wire_write", "H6125WireWrite")


H66a0VideoCommand = load_generated_class("h66a0_video_command", "H66a0VideoCommand")


_U1_MAX = 0xFF


_A3_MAX_CONTENT = _U1_MAX * A3_CHUNK_SIZE


# The A3 line count is a u1, so a framed scene parameter spans at most 255 lines of 17 bytes.
MAX_SCENE_PARAM_BYTES = _A3_MAX_CONTENT


class SceneParameterTooLargeError(ValueError):
    """A built scene exceeds the byte limits the generated A3 fields can encode."""


class ProtocolParseRejection(StrEnum):
    INVALID_LENGTH = "invalid_length"
    INVALID_CHECKSUM = "invalid_checksum"
    UNSUPPORTED_MODEL = "unsupported_model"
    SCHEMA_REJECTED = "schema_rejected"
    SEMANTIC_REJECTED = "semantic_rejected"


@dataclass(frozen=True, slots=True)
class ProtocolParseResult:
    parsed: Any | None
    parser: str | None
    rejection: ProtocolParseRejection | None


DIY_PAINTED_EFFECTS = frozenset(DiyType03.Effect.__members__)


_BLANK_SCREEN_LOW_BRIGHTNESS_SECONDS = 10


_BLANK_SCREEN_SAME_TONE_SECONDS = 120


def check_generated_tree(value: Any, seen: set[int] | None = None) -> None:
    seen = seen or set()
    if not isinstance(value, ReadWriteKaitaiStruct) or id(value) in seen:
        return
    seen.add(id(value))
    for name, child in tuple(vars(value).items()):
        if name.startswith("_"):
            continue
        if isinstance(child, ReadWriteKaitaiStruct):
            check_generated_tree(child, seen)
        elif isinstance(child, list):
            for item in child:
                check_generated_tree(item, seen)
    value._check()


_check_tree = check_generated_tree


def _write(value: ReadWriteKaitaiStruct, length: int) -> bytes:
    stream = KaitaiStream(io.BytesIO(bytes(length)))
    value._write(stream)
    return cast(bytes, stream.to_byte_array())


_SERIALIZE_MEASURE_BOUND = 1 << 16


def _serialized_length(value: ReadWriteKaitaiStruct) -> int:
    """Return the serialized length of a checked struct from the generated writer.

    Kaitai's writer needs a pre-sized buffer, so an oversized write is measured by the
    trailing ``size-eos`` consistency check, whose ``actual`` is the unused byte count.
    """
    try:
        _write(value, _SERIALIZE_MEASURE_BOUND)
    except ConsistencyError as error:
        return _SERIALIZE_MEASURE_BOUND - int(error.actual)
    return cast(int, value._io.pos())


def native_body_length(root: Any) -> int:
    _check_tree(root)
    length = _serialized_length(root)
    if not 0 < length <= _SERIALIZE_MEASURE_BOUND:
        raise ValueError("Native effect body exceeds the serialization bound")
    return length


def serialize_native_body(root: Any) -> bytes:
    """Write a complete native body, retaining its generated lengths and opaque fields."""
    return _write(root, native_body_length(root))


def adopt_native_body(value: Any, parent: Any) -> Any:
    """Bind a parsed generated subtree to a new parent without serialising it."""
    value._parent, value._root = parent, parent._root
    for name, child in tuple(vars(value).items()):
        if name.startswith("_"):
            continue
        if isinstance(child, ReadWriteKaitaiStruct):
            adopt_native_body(child, value)
        elif isinstance(child, list):
            for item in child:
                if isinstance(item, ReadWriteKaitaiStruct):
                    adopt_native_body(item, value)
    return value


def _serialize_a3_scene_param(root: Any, *, scene_type_size: int = 1) -> bytes:
    """Frame a built A3 scene root and return its parameter bytes without envelope padding.

    ``linecount`` only sits in the stripped header, so the parameter is independent of it;
    it is still set to the value a reassembled frame would carry.
    """
    root.header = _a3_header(root)
    _check_tree(root)
    content_size = _serialized_length(root)
    if content_size > _A3_MAX_CONTENT:
        raise SceneParameterTooLargeError(
            f"scene content is {content_size} bytes but the A3 line count only encodes {_A3_MAX_CONTENT}"
        )
    root.header.linecount = max(2, math.ceil(content_size / A3_CHUNK_SIZE))
    _check_tree(root)
    envelope = _write(root, content_size)
    return envelope[len(root.header.marker) + 1 + scene_type_size :]


def _serialize_xor(root: Any, length: int = 20) -> bytes:
    root.checksum = 0
    _check_tree(root)
    provisional = _write(root, length)
    root.checksum = xor_checksum(provisional[:-1])
    _check_tree(root)
    return _write(root, length)


H6046CommandWrite = load_generated_class("h6046_command_write", "H6046CommandWrite")
H6046StatusQuery = load_generated_class("h6046_status_query", "H6046StatusQuery")
H6046StatusReply = load_generated_class("h6046_status_reply", "H6046StatusReply")
H6046CommandAck = load_generated_class("h6046_command_ack", "H6046CommandAck")
H6046EffectUpload = load_generated_class("h6046_effect_upload", "H6046EffectUpload")
H6046MusicBody = load_generated_class("h6046_music_body", "H6046MusicBody")
H6053WireWrite = load_generated_class("h6053_wire_write", "H6053WireWrite")
H6053StatusReply = load_generated_class("h6053_status_reply", "H6053StatusReply")
H6053LegacyStatusReply = load_generated_class("h6053_legacy_status_reply", "H6053LegacyStatusReply")
H6053EffectUpload = load_generated_class("h6053_effect_upload", "H6053EffectUpload")
H6053CommandAck = load_generated_class("h6053_command_ack", "H6053CommandAck")

H6072CommandWrite = load_generated_class("h6072_command_write", "H6072CommandWrite")
H607cSceneBody = load_generated_class("h607c_scene_body", "H607cSceneBody")
H607cCommandWrite = load_generated_class("h607c_command_write", "H607cCommandWrite")
H607cControl = load_generated_class("h607c_control", "H607cControl")
H607cStatusQuery = load_generated_class("h607c_status_query", "H607cStatusQuery")
H607cStatusReply = load_generated_class("h607c_status_reply", "H607cStatusReply")
H607cCommandAck = load_generated_class("h607c_command_ack", "H607cCommandAck")
H607cMusicWrite = load_generated_class("h607c_music_write", "H607cMusicWrite")
H607cMusicBody = load_generated_class("h607c_music_body", "H607cMusicBody")
H607cEffectUpload = load_generated_class("h607c_effect_upload", "H607cEffectUpload")
H607cDiyBody = load_generated_class("h607c_diy_body", "H607cDiyBody")
H607cPaintBody = load_generated_class("h607c_paint_body", "H607cPaintBody")
H6072StatusReply = load_generated_class("h6072_status_reply", "H6072StatusReply")
H6072StatusQuery = load_generated_class("h6072_status_query", "H6072StatusQuery")
H6072LegacyQuery = load_generated_class("h6072_legacy_query", "H6072LegacyQuery")
H6072MusicWrite = load_generated_class("h6072_music_write", "H6072MusicWrite")
H6072MusicBody = load_generated_class("h6072_music_body", "H6072MusicBody")
H6072MusicAck = load_generated_class("h6072_music_ack", "H6072MusicAck")

H619aStatusReply = load_generated_class("h619a_status_reply", "H619aStatusReply")
H619aLegacyStatusReply = load_generated_class("h619a_legacy_status_reply", "H619aLegacyStatusReply")
H618aStatusReply = load_generated_class("h618a_status_reply", "H618aStatusReply")
H618aPact3StatusReply = load_generated_class("h618a_pact3_status_reply", "H618aPact3StatusReply")
H618aLegacyStatusReply = load_generated_class("h618a_legacy_status_reply", "H618aLegacyStatusReply")


_STATUS_ROOTS = {
    "H6093": ("h6093_status_reply", H6093StatusReply),
    "H705A": ("h705a_status_reply", H705aStatusReply),
    "H6181": ("h6181_status_reply", H6181StatusReply),
    "H6181-modern": ("h6181_modern_status_reply", H6181ModernStatusReply),
    "H6159": ("h6159_status_reply", H6159StatusReply),
    "H6139": ("h6139_status_reply", H6139StatusReply),
    "H6182": ("h6182_status_reply", H6182StatusReply),
    "H6182-modern": ("h6182_modern_status_reply", H6182ModernStatusReply),
    "H619A": ("h619a_status_reply", H619aStatusReply),
    "H619A-legacy": ("h619a_legacy_status_reply", H619aLegacyStatusReply),
    "H618A": ("h618a_status_reply", H618aStatusReply),
    "H618A-pact3": ("h618a_pact3_status_reply", H618aPact3StatusReply),
    "H618A-legacy": ("h618a_legacy_status_reply", H618aLegacyStatusReply),
    "H60B0": ("h60b0_status_reply", H60b0StatusReply),
    "H60B2": ("h60b2_status_reply", H60b2StatusReply),
    "H605C": ("h605c_status_reply", H605cStatusReply),
    "H1771": ("h1771_status_reply", H1771StatusReply),
    "H600A": ("h600a_status_reply", H600aStatusReply),
    "H6072": ("h6072_status_reply", H6072StatusReply),
    "H607C": ("h607c_status_reply", H607cStatusReply),
    "H6046": ("h6046_status_reply", H6046StatusReply),
    "H6053": ("h6053_status_reply", H6053StatusReply),
    "H6053-legacy": ("h6053_legacy_status_reply", H6053LegacyStatusReply),
    "H60A1": ("h60a1_status_reply", H60a1StatusReply),
    "H60A6": ("h60a6_status_reply", H60a6StatusReply),
    "H601C": ("h601c_status_reply", H601cStatusReply),
    "H6076": ("h6076_status_reply", H6076StatusReply),
    "H6102": ("h6102_status_reply", H6102StatusReply),
    "H6102-legacy": ("h6102_legacy_status_reply", H6102LegacyStatusReply),
    "H6102-intermediate": ("h6102_intermediate_status_reply", H6102IntermediateStatusReply),
    "H6117": ("h6117_status_reply", H6117StatusReply),
    "H6117-legacy": ("h6117_legacy_status_reply", H6117LegacyStatusReply),
    "H612A": ("h612a_status_reply", H612aStatusReply),
    "H6125": ("h6125_status_reply", H6125StatusReply),
    "H6127-legacy": ("h6127_legacy_status_reply", H6127LegacyStatusReply),
    "H6127": ("h6127_status_reply", H6127StatusReply),
    "H6127-intermediate": ("h6127_intermediate_status_reply", H6127IntermediateStatusReply),
    "H6125-modern": ("h6125_modern_status_reply", H6125ModernStatusReply),
    "H6125-legacy": ("h6125_legacy_status_reply", H6125LegacyStatusReply),
    "H6125-intermediate": ("h6125_intermediate_status_reply", H6125IntermediateStatusReply),
    "H6099": ("h6099_status_reply", H6099StatusReply),
    "H8604": ("h8604_status_reply", H8604StatusReply),
    "H6097": ("h6097_status_reply", H6097StatusReply),
    "H66A0": ("h66a0_status_reply", H66a0StatusReply),
    "H1A42": ("h1a42_status_reply", H1a42StatusReply),
    "H1A43": ("h1a43_status_reply", H1a43StatusReply),
    "H1AB2": ("h1ab2_status_reply", H1ab2StatusReply),
    "H61F5": ("h61f5_status_reply", H61f5StatusReply),
    "H617A": ("status_reply", StatusReply),
    "H617C": ("h617c_status_reply", H617cStatusReply),
    "H6020": ("h6020_status_reply", H6020StatusReply),
    "H6022": ("h6022_status_reply", H6022StatusReply),
    "H7025": ("h7025_status_reply", H7025StatusReply),
    "H6179": ("h6179_status_reply", H6179StatusReply),
    "H6199": ("h6199_status_reply", H6199StatusReply),
    "H6199-Pact1": ("h6199_pact1_status_reply", H6199Pact1StatusReply),
    "H7020": ("h7020_status_reply", H7020StatusReply),
}


_COMMAND_ROOTS = {
    "H1AB2": ("h1ab2_command_write", H1ab2CommandWrite),
    "H705A": ("h705a_command_write", H705aCommandWrite),
    "H6181": ("h6181_command_write", H6181CommandWrite),
    "H60B0": ("h60b0_command_write", H60b0CommandWrite),
    "H1771": ("h1771_command_write", H1771CommandWrite),
    "H600A": ("h600a_command_write", H600aCommandWrite),
    "H6072": ("h6072_command_write", H6072CommandWrite),
    "H6072-legacy": ("h6072_command_write", H6072CommandWrite),
    "H607C": ("h607c_command_write", H607cCommandWrite),
    "H6046": ("h6046_command_write", H6046CommandWrite),
    "H601C": ("h601c_command_write", H601cCommandWrite),
    "H6099": ("h6099_command_write", H6099CommandWrite),
    "H617A": ("command_write", CommandWrite),
    "H6179": ("h6179_command_write", H6179CommandWrite),
    "H6199": ("h6199_command_write", H6199CommandWrite),
    "H7020": ("h7020_command_write", H7020CommandWrite),
}

_A3_UPLOAD_ROOTS = {
    "H1AB2": ("h1ab2_command_write.upload_frame", H1ab2CommandWrite.UploadFrame),
    "H617A": ("command_write.upload_frame", CommandWrite.UploadFrame),
}


def _a3_upload_parser(command_grammar: str | None) -> tuple[str, dict[str, tuple[str, type[Any]]]]:
    parser = command_grammar if command_grammar in _A3_UPLOAD_ROOTS else "H617A"
    return parser, {parser: _A3_UPLOAD_ROOTS[parser]}


_EXTENDED_STATIC_ROOTS = {
    "H612A": ("h612a_extended_static_write", H612aExtendedStaticWrite),
    "H61F5": ("h61f5_extended_static_write", H61f5ExtendedStaticWrite),
}


_STATUS_QUERY_ROOTS = {
    "H1AB2": ("status_query", StatusQuery),
    "H705A": ("h705a_status_query", H705aStatusQuery),
    "H6181": ("h6181_status_query", H6181StatusQuery),
    "H60B0": ("h60b0_status_query", H60b0StatusQuery),
    "H1771": ("h1771_status_query", H1771StatusQuery),
    "H600A": ("status_query", StatusQuery),
    "H6072": ("h6072_status_query", H6072StatusQuery),
    "H6072-legacy": ("h6072_legacy_query", H6072LegacyQuery),
    "H607C": ("h607c_status_query", H607cStatusQuery),
    "H6046": ("h6046_status_query", H6046StatusQuery),
    "H601C": ("status_query", StatusQuery),
    "H6099": ("h6099_status_query", H6099StatusQuery),
    "H617A": ("status_query", StatusQuery),
    "H6179": ("h6179_status_query", H6179StatusQuery),
    "H6199": ("h6199_status_query", H6199StatusQuery),
    "H7020": ("h7020_status_query", H7020StatusQuery),
}


_H6076_ACK_ROOTS = {
    "H1771": ("h1771_music_ack", H1771MusicAck),
    "H6076": ("h6076_music_ack", H6076MusicAck),
    "H6072": ("h6072_music_ack", H6072MusicAck),
}


_MUSIC_WRITE_ROOTS = {
    "H8604": ("h8604_music_write", H8604MusicWrite),
    "H6022": ("h6022_music_write", H6022MusicWrite),
    "H705A": ("h705a_music_write", H705aMusicWrite),
    "H60B2": ("h60b2_music_write", H60b2MusicWrite),
    "H6072": ("h6072_music_write", H6072MusicWrite),
    "H607C": ("h607c_music_write", H607cMusicWrite),
    "H6097": ("h6097_music_write", H6097MusicWrite),
    "H6076": ("h6076_music_write", H6076MusicWrite),
    "H66A0": ("h66a0_music_write", H66a0MusicWrite),
    "H1A42": ("h1a42_music_write", H1a42MusicWrite),
    "H1AB2": ("h1ab2_music_write", H1ab2MusicWrite),
    "H61F5": ("h61f5_music_write", H61f5MusicWrite),
    "H7025": ("h7025_music_write", H7025MusicWrite),
}

_H8604_VIDEO_ROOTS = {
    "H8604-video": ("h8604_video_settings", H8604VideoSettings),
}


_COMMAND_ACK_ROOTS = {
    "H705A": ("h617a_command_ack", H617aCommandAck),
    "H6181": ("h6181_command_ack", H6181CommandAck),
    "H60B0": ("h60b0_command_ack", H60b0CommandAck),
    "H600A": ("h600a_command_ack", H600aCommandAck),
    "H607C": ("h607c_command_ack", H607cCommandAck),
    "H6046": ("h6046_command_ack", H6046CommandAck),
    "H6053": ("h6053_command_ack", H6053CommandAck),
    "H60A6": ("h60a6_command_ack", H60a6CommandAck),
    "H6125": ("h6125_command_ack", H6125CommandAck),
    "H6099": ("h6099_command_ack", H6099CommandAck),
    "H617A": ("h617a_command_ack", H617aCommandAck),
    "H6199": ("h6199_command_ack", H6199CommandAck),
    "H7020": ("h617a_command_ack", H617aCommandAck),
}


def _has_unknown_discriminator(parsed: Any, parser: str) -> bool:
    if getattr(parsed.opcode, "name", None) is None:
        return True
    if parser == "h61f5_extended_static_write":
        return not parsed.is_static
    if parser == "h612a_extended_static_write":
        return not parsed.is_static
    if parser in {
        "command_write",
        "h1ab2_command_write",
        "h1771_command_write",
        "h60b0_command_write",
        "h7020_command_write",
        "h705a_command_write",
        "h607c_command_write",
    } and (parsed.opcode.name == "multi"):
        sub = getattr(parsed.body.sub, "name", None)
        return (
            sub is None
            or (
                parser in {"h1771_command_write", "h7020_command_write", "h705a_command_write", "h607c_command_write"}
                and sub == "static"
                and not parsed.is_static
            )
            or (
                parser == "h7020_command_write"
                and sub == "music"
                and getattr(parsed.body.sub_body.mode_id, "name", None) is None
            )
        )
    if parser in {"h6046_command_write", "h6199_command_write"} and parsed.opcode.name == "mode":
        mode = getattr(parsed.body.sub_mode, "name", None)
        return mode is None or (mode == "static_colour" and getattr(parsed.body.detail.operation, "name", None) is None)
    return False


def _parse_xor_frame(
    frame: bytes,
    grammar: str | None,
    roots: dict[str, tuple[str, Any]],
) -> ProtocolParseResult:
    if len(frame) != 20:
        return ProtocolParseResult(None, None, ProtocolParseRejection.INVALID_LENGTH)
    if xor_checksum(frame[:-1]) != frame[-1]:
        return ProtocolParseResult(None, None, ProtocolParseRejection.INVALID_CHECKSUM)
    if grammar is None:
        return ProtocolParseResult(None, None, ProtocolParseRejection.UNSUPPORTED_MODEL)
    root = roots.get(grammar)
    if root is None:
        return ProtocolParseResult(None, None, ProtocolParseRejection.UNSUPPORTED_MODEL)
    parser, root_type = root
    try:
        parsed = root_type(KaitaiStream(io.BytesIO(frame)))
        parsed._read()
    except KaitaiStructError, UnicodeDecodeError, EOFError:
        return ProtocolParseResult(None, parser, ProtocolParseRejection.SCHEMA_REJECTED)
    return ProtocolParseResult(parsed, parser, None)


def new_child(struct_type: Any, parent: Any) -> Any:
    """Construct a read-write child struct bound to ``parent`` and its root."""
    return struct_type(None, parent, parent._root)


_child = new_child


def _rgb(parent: Any, red: int, green: int, blue: int) -> Any:
    colour = _child(GoveeShared.Rgb, parent)
    colour.red = max(0, min(255, red))
    colour.green = max(0, min(255, green))
    colour.blue = max(0, min(255, blue))
    return colour


def new_rgb(parent: Any, rgb: tuple[int, int, int]) -> Any:
    """Construct a shared RGB triple bound to ``parent`` from a colour tuple."""
    return _rgb(parent, *rgb)


def _a3_header(parent: Any) -> Any:
    header = _child(GoveeCommon.A3Header, parent)
    header.marker = b"\x01"
    header.linecount = 2
    return header


def _set_effect_layer_lengths(records: list[Any]) -> None:
    for record in records:
        check_generated_tree(record.body)
        body_length = _serialized_length(record.body)
        if body_length > _U1_MAX:
            raise SceneParameterTooLargeError(
                f"layer body is {body_length} bytes but the record length field only encodes {_U1_MAX}"
            )
        record.len_body = body_length


def encode_wire_brightness(percent: int, wire_range: tuple[int, int]) -> int:
    """Map a 1..100 percentage onto a device register range with a linear rule."""
    if not isinstance(percent, int) or isinstance(percent, bool) or not 1 <= percent <= 100:
        raise ValueError("brightness must be an integer from 1 to 100")
    low, high = wire_range
    return (low * 100 + (percent - 1) * (high - low + 3)) // 100


def decode_wire_brightness(raw: int, wire_range: tuple[int, int] | None) -> int:
    """Invert encode_wire_brightness; clamp non-zero unsigned bytes to the declared range."""
    if wire_range is None:
        raise ValueError("brightness register range is not declared")
    low, high = wire_range
    if not isinstance(raw, int) or isinstance(raw, bool) or not 1 <= raw <= 255:
        raise ValueError(f"brightness register must be an integer from {low} to {high}")
    clamped = min(max(raw, low), high)
    return max(1, min(100, 1 - (-((clamped - low) * 100) // (high - low + 3))))
