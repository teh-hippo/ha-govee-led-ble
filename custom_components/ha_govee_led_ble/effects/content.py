"""Saved effects: the library item envelope and its content document.

Content stays the JSON document the editor wrote. The compiler interprets the kinds a model can run;
other kinds are carried unchanged.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

EFFECT_SCHEMA_VERSION = 2
MAX_EFFECT_NAME_LENGTH = 128
_KIND_MAX_LENGTH = 128
_CHANNELS = 3
_CHANNEL_MAX = 0xFF
MAX_TIMESTAMP_LENGTH = 64
MAX_SAFE_INTEGER = 9_007_199_254_740_991  # the largest integer the frontend's JSON numbers hold exactly
MAX_EFFECT_DOCUMENT_BYTES = 65_536
MAX_LIBRARY_ITEMS = 256
SOURCE_KINDS = frozenset({"authored", "imported", "catalogue_template", "migrated"})
PAINTED_KIND = "painted"
PALETTE_KIND = "palette"
PALETTE_COMBINED_KIND = "palette_combined"
LAYERED_KIND = "layered"
STATIC_RGB_KIND = "static_rgb"
NATIVE_DIY_KIND = "native_diy"
NATIVE_PAINT_KIND = "native_paint"
ACCUMULATION_KIND = "accumulation"
SIZED_PALETTE_KIND = "sized_palette"
DUAL_SECTION_KIND = "dual_section"
NATIVE_KINDS = frozenset({NATIVE_DIY_KIND, NATIVE_PAINT_KIND, ACCUMULATION_KIND, SIZED_PALETTE_KIND, DUAL_SECTION_KIND})
MUSIC_KIND = "music"
VIDEO_KIND = "video"
SCENE_BUILTIN_KIND = "scene_builtin"
SCENE_GROUPS_KIND = "scene_groups"
SCENE_PALETTE_KIND = "scene_palette"
SCENE_LAYERED_KIND = "scene_layered"


class EffectError(ValueError):
    """Effect data is malformed or cannot run on the target."""


def canonical_hash(document: Mapping[str, Any]) -> str:
    encoded = json.dumps(document, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sha256(encoded.encode()).hexdigest()


def check_document(value: object, name: str, maximum: int = MAX_EFFECT_DOCUMENT_BYTES) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise EffectError(f"{name} must be a mapping")
    try:
        size = len(json.dumps(value, allow_nan=False, separators=(",", ":")).encode())
    except (TypeError, ValueError) as err:
        raise EffectError(f"{name} is not JSON: {err}") from err
    if size > maximum:
        raise EffectError(f"{name} must not exceed {maximum} bytes")
    return value


def check_timestamp(value: object, name: str) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= MAX_TIMESTAMP_LENGTH:
        raise EffectError(f"{name} must be a timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as err:
        raise EffectError(f"{name} must be an ISO timestamp") from err
    if parsed.tzinfo is None:
        raise EffectError(f"{name} must include a time zone")
    return value


def content_document(value: object) -> dict[str, Any]:
    content = dict(check_document(value, "effect content"))
    kind = content.get("kind")
    if not isinstance(kind, str) or not 0 < len(kind) <= _KIND_MAX_LENGTH:
        raise EffectError("effect content kind must be a string")
    return content


@dataclass(frozen=True)
class Item:
    id: str
    version: int
    updated_at: str
    name: str
    content: dict[str, Any]
    content_hash: str | None = None
    origin: dict[str, Any] = field(default_factory=lambda: {"kind": "authored", "source_id": None})
    target_hint: dict[str, Any] | None = None
    extensions: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.version, int)
            or isinstance(self.version, bool)
            or not 1 <= self.version <= MAX_SAFE_INTEGER
        ):
            raise EffectError("effect version must be a positive integer")
        check_timestamp(self.updated_at, "effect updated timestamp")
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > MAX_EFFECT_NAME_LENGTH:
            raise EffectError(f"effect name must contain 1 to {MAX_EFFECT_NAME_LENGTH} characters")
        if self.origin.get("kind") not in SOURCE_KINDS:
            raise EffectError("effect origin kind is unknown")
        if self.content_hash is None:
            object.__setattr__(self, "content_hash", canonical_hash(self.content))
        check_document(self.to_dict(), "effect document")

    @classmethod
    def new(cls, name: str, content: Mapping[str, Any], origin: Mapping[str, Any] | None = None) -> Item:
        return cls(
            id=str(uuid4()),
            version=1,
            updated_at=datetime.now(UTC).isoformat(),
            name=name,
            content=content_document(content),
            origin=dict(origin or {"kind": "authored", "source_id": None}),
        )

    @classmethod
    def from_dict(cls, raw: object) -> Item:
        """A stored or submitted item; its stored content hash is kept as written."""
        document = check_document(raw, "effect document")
        if document.get("schema_version") != EFFECT_SCHEMA_VERSION:
            raise EffectError(f"unsupported effect schema version {document.get('schema_version')!r}")
        try:
            item_id = str(UUID(document["id"]))
            origin = dict(document["origin"])
            content_hash = document["content_hash"]
            if not isinstance(content_hash, str):
                raise TypeError("content hash must be a string")
            return cls(
                id=item_id,
                version=document["version"],
                updated_at=document["updated_at"],
                name=document["name"],
                content=content_document(document["content"]),
                content_hash=content_hash,
                origin={"kind": origin.get("kind"), "source_id": origin.get("source_id")},
                target_hint=None if document.get("target_hint") is None else dict(document["target_hint"]),
                extensions=dict(document.get("extensions", {})),
            )
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise EffectError(f"effect document is invalid: {err}") from err

    def to_dict(self) -> dict[str, Any]:
        document: dict[str, Any] = {
            "schema_version": EFFECT_SCHEMA_VERSION,
            "id": self.id,
            "version": self.version,
            "updated_at": self.updated_at,
            "name": self.name,
            "content": self.content,
            "content_hash": self.content_hash,
            "origin": self.origin,
            "extensions": self.extensions,
        }
        if self.target_hint is not None:
            document["target_hint"] = self.target_hint
        return document

    @property
    def kind(self) -> str:
        return str(self.content["kind"])


def _int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def rgb(value: object, name: str) -> tuple[int, int, int]:
    if (
        not isinstance(value, Sequence)
        or isinstance(value, str)
        or len(value) != _CHANNELS
        or not all(_int(channel) and 0 <= channel <= _CHANNEL_MAX for channel in value)
    ):
        raise EffectError(f"{name} must contain three integer channels from 0 to {_CHANNEL_MAX}")
    return (value[0], value[1], value[2])


def integer(raw: Mapping[str, Any], key: str, low: int, high: int) -> int:
    value = raw.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise EffectError(f"{key} must be an integer from {low} to {high}")
    return value
