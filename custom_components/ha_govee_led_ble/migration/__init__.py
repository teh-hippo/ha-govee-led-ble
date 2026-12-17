"""Temporary upgrade bridge for profiles saved before 9.0."""

import copy
import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from ..defaults import STORES as DEFAULTS
from ..defaults import TEMPLATE_DEFAULTS
from ..effects.compiler import compile_content
from ..effects.content import EffectError, canonical_hash
from ..models.registry import MODELS
from ..models.rules import outcomes
from ..storage import Doc, Document, StorageError
from ..studio.store import LIBRARY, STORES, Library

_LOGGER = logging.getLogger(__name__)
_KINDS = {"music_profile": "music", "video_profile": "video"}


def _convert(record: Doc) -> bool:
    content = record["content"]
    if content["kind"] not in _KINDS:
        return False
    model = content["model"]
    if record.get("model", model) != model or canonical_hash(content) != record["content_hash"]:
        raise StorageError("Inconsistent saved profile")
    converted = {key: value for key, value in content.items() if key != "model"}
    converted["kind"] = _KINDS[content["kind"]]
    for resolved in outcomes(MODELS[model]):
        try:
            compile_content(resolved, converted)
        except EffectError:
            continue
        break
    else:
        raise StorageError("Unsupported saved profile")
    record.update(content=converted, content_hash=canonical_hash(converted))
    return True


def _convert_defaults(data: Doc) -> None:
    for entry_id, records in data["devices"].items():
        if len({record["model"] for record in records.values()}) > 1:
            raise StorageError("Conflicting models for saved defaults")
        for template_id, record in records.items():
            if record["config_entry_id"] != entry_id or record["template_id"] != template_id:
                raise StorageError("Mismatched saved default identity")
            if not _convert(record):
                raise StorageError("Unknown template default")
            content = record["content"]
            if template_id != f"template:{content['kind']}:{content['mode']}":
                raise StorageError("Mismatched saved default mode")


async def _upgrade(hass: HomeAssistant, key: str) -> None:
    library = key == LIBRARY
    target = Document(hass, key, STORES[key] if library else DEFAULTS[key])
    source = target if library else Document(hass, key, (1, 0, {"devices": {}}))
    try:
        original = await source.store.async_load()
    except StorageError:
        if library:
            raise
        await target.load()
        return
    if original is None:
        return
    if library:
        items = original["items"]
        if not any(item["content"]["kind"] in _KINDS for item in items.values()):
            return
        data = copy.deepcopy(original)
        for item in data["items"].values():
            _convert(item)
        target.data = data
        Library(target).validate()
    else:
        data = copy.deepcopy(original)
        _convert_defaults(data)

    backup = Document(hass, f"{key}.pre_rebuild_backup", (1, 1, {}))
    if await backup.store.async_load() is None:
        await backup.store.async_save(original)
    if await backup.store.async_load() != original:
        raise StorageError("Cannot verify saved profile backup")
    await target.store.async_save(data)


async def async_upgrade_profiles(hass: HomeAssistant) -> bool:
    """Upgrade independent documents before their normal readers start."""
    failed = False
    for key in (TEMPLATE_DEFAULTS, LIBRARY):
        try:
            await _upgrade(hass, key)
        except (HomeAssistantError, StorageError, OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            _LOGGER.warning("Could not upgrade %s (%s)", key, type(err).__name__)
            failed = True
    return not failed
