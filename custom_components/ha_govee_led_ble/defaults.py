"""Each lamp's saved defaults for its named effects: the user's own version of a scene, or of a music or video mode.

The integration owns them per lamp and applies them whether or not Effect Studio is on; Studio only edits them
(architecture §4, what a named effect means on a lamp).
"""

import logging
from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .effects.compiler import compile_content
from .effects.content import EffectError, canonical_hash
from .models.authoring import layered_template, music_template, video_template
from .models.catalogue import Scene as CatalogueScene
from .models.vocab import Model
from .protocol.writers import native_bodies
from .runtime import intents
from .runtime.intents import Intent, MusicIntent, NativeEffect, Scene, VideoIntent
from .storage import FIRST, Doc, Document, Spec, StorageError, accept

_LOGGER = logging.getLogger(__name__)

SCENE_DEFAULTS = f"{DOMAIN}.native_scene_defaults"
TEMPLATE_DEFAULTS = f"{DOMAIN}.catalogue_template_defaults"
MAX_TEMPLATES_PER_LAMP = 64
_TEMPLATE_DEFAULTS_V1 = FIRST
_TEMPLATE_DEFAULTS = (1, 1)


async def _migrate_template_defaults(major: int, minor: int, data: Doc) -> Doc:
    if (major, minor) == _TEMPLATE_DEFAULTS:
        return data
    if (major, minor) != _TEMPLATE_DEFAULTS_V1:
        raise StorageError(f"cannot read store version {major}.{minor}")
    devices = {}
    for entry_id, records in data["devices"].items():
        migrated = {}
        for template_id, stored in records.items():
            content = stored.get("content")
            record = stored
            if isinstance(content, dict) and content.get("kind") in {"music_profile", "video_profile"}:
                content = {**content, "kind": "music" if content["kind"] == "music_profile" else "video"}
                record = {**stored, "content": content, "content_hash": canonical_hash(content)}
            migrated[template_id] = record
        devices[entry_id] = migrated
    return {**data, "devices": devices}


_STORES: dict[str, Spec] = {
    SCENE_DEFAULTS: (*FIRST, accept(FIRST), {"devices": {}}),
    TEMPLATE_DEFAULTS: (*_TEMPLATE_DEFAULTS, _migrate_template_defaults, {"devices": {}}),
}


class Defaults:
    def __init__(self, hass: HomeAssistant) -> None:
        self.docs = {key: Document(hass, key, spec) for key, spec in _STORES.items()}

    async def load(self) -> None:
        for document in self.docs.values():
            await document.load()

    def scene(self, entry_id: str, scene_id: int, effect_id: int) -> dict[str, Any] | None:
        found: dict[str, Any] | None = self._lamp(SCENE_DEFAULTS, entry_id).get(f"{scene_id}:{effect_id}")
        return found

    def template(self, entry_id: str, template_id: str) -> dict[str, Any] | None:
        found: dict[str, Any] | None = self._lamp(TEMPLATE_DEFAULTS, entry_id).get(template_id)
        return found

    def saved(self, entry_id: str, model: Model, intent: Intent) -> Intent | None:
        """The lamp's saved default for the named effect a request runs, as a request; None: the catalogue's. One
        that no longer compiles is refused rather than passed over, so the lamp never runs what the user replaced."""
        match intent:
            case Scene(key) if model.scenes is not None and (scene := model.scenes.by_name.get(key)) is not None:
                return self.saved_scene(entry_id, key, scene)
            case MusicIntent(mode):
                template = f"template:music:{mode}"
            case VideoIntent(mode):
                template = f"template:video:{mode}"
            case _:
                return None
        record = self.template(entry_id, template)
        if record is None or record.get("model") != model.sku:
            return None
        return compile_content(model, record["content"]).intent

    async def set_template(
        self, entry_id: str, model: Model, template_id: str, content: Mapping[str, Any], updated_at: str
    ) -> bool:
        """Save the user's own version of a catalogue template, one the lamp runs; one equal to the catalogue's
        removes it instead. Whether a default is now kept."""
        if not template_id.startswith(("template:music:", "template:video:")):
            raise EffectError("only music and video templates keep per-lamp defaults")
        catalogue = catalogue_template(model, template_id)
        if any(content.get(key) != catalogue.get(key) for key in ("kind", "mode")):
            raise EffectError("the default is not a version of this template")
        compiled = compile_content(model, content)
        for step in intents.steps(model, compiled.intent, lambda _key: None):
            intents.frames(model, step)
        if canonical_hash(content) == canonical_hash(catalogue):
            await self.reset_template(entry_id, template_id)
            return False
        record = {
            "config_entry_id": entry_id,
            "model": model.sku,
            "template_id": template_id,
            "updated_at": updated_at,
            "content": dict(content),
            "content_hash": canonical_hash(content),
        }

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {**data["devices"].get(entry_id, {}), template_id: record}
            if len(lamp) > MAX_TEMPLATES_PER_LAMP:
                raise EffectError(f"a lamp keeps at most {MAX_TEMPLATES_PER_LAMP} template defaults")
            return {**data, "devices": {**data["devices"], entry_id: lamp}}

        await self.docs[TEMPLATE_DEFAULTS].update(change)
        return True

    async def set_scene(
        self,
        entry_id: str,
        model: Model,
        scene_id: int,
        effect_id: int,
        content: Mapping[str, Any],
        updated_at: str,
        *,
        check: Callable[[Intent], object] | None = None,
    ) -> bool:
        """Save an encoded scene body when it differs from the catalogue."""
        scene = _scene(model, scene_id, effect_id)
        if content.get("template") != {"scene_id": scene_id, "effect_id": effect_id}:
            raise EffectError("scene content is not for this catalogue entry")
        speed = content.get("speed_index")
        if speed is not None and (
            not isinstance(speed, int) or isinstance(speed, bool) or not 0 <= speed < scene.speed_options
        ):
            raise EffectError("scene speed index is outside its catalogue range")
        intent = compile_content(model, content).intent
        for step in intents.steps(model, intent, lambda _key: None):
            intents.frames(model, step)
        if isinstance(intent, Scene):
            body = intent.body if intent.body is not None else scene.param
        elif isinstance(intent, NativeEffect) and intent.scene:
            body = native_bodies.encode(intent.body)
        else:
            raise EffectError("scene content did not compile as a scene")
        if check is not None:
            check(intent)
        canonical_speed = scene.speed_default if speed is None else speed
        if body == scene.param and canonical_speed == scene.speed_default:
            await self.reset_scene(entry_id, scene_id, effect_id)
            return False
        record = {
            "config_entry_id": entry_id,
            "scene_id": scene_id,
            "effect_id": effect_id,
            "speed_index": speed,
            "canonical_body": body.hex(),
            "updated_at": updated_at,
        }
        identity = f"{scene_id}:{effect_id}"

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {**data["devices"].get(entry_id, {}), identity: record}
            if len(lamp) > MAX_TEMPLATES_PER_LAMP:
                raise EffectError(f"a lamp keeps at most {MAX_TEMPLATES_PER_LAMP} scene defaults")
            return {**data, "devices": {**data["devices"], entry_id: lamp}}

        await self.docs[SCENE_DEFAULTS].update(change)
        return True

    def saved_scene(
        self, entry_id: str, key: str, scene: CatalogueScene, requested_speed: int | None = None
    ) -> Scene | None:
        """Resolve a scene's saved body and speed, allowing an explicit speed to override the saved one."""
        record = None if scene.template is None else self.scene(entry_id, *scene.template)
        if record is None:
            return None
        speed = requested_speed
        if speed is None:
            saved_speed = record.get("speed_index")
            speed = (
                saved_speed
                if isinstance(saved_speed, int)
                and not isinstance(saved_speed, bool)
                and saved_speed in range(scene.speed_options)
                else None
            )
        return Scene(key, speed, bytes.fromhex(record["canonical_body"]))

    async def reset_scene(self, entry_id: str, scene_id: int, effect_id: int) -> None:
        identity = f"{scene_id}:{effect_id}"

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {key: value for key, value in data["devices"].get(entry_id, {}).items() if key != identity}
            devices = {key: value for key, value in data["devices"].items() if key != entry_id}
            return {**data, "devices": devices | ({entry_id: lamp} if lamp else {})}

        if identity in self._lamp(SCENE_DEFAULTS, entry_id):
            await self.docs[SCENE_DEFAULTS].update(change)

    async def reset_template(self, entry_id: str, template_id: str) -> None:
        """Forget the user's own version: the next run takes the catalogue's."""

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {k: v for k, v in data["devices"].get(entry_id, {}).items() if k != template_id}
            devices = {k: v for k, v in data["devices"].items() if k != entry_id}
            return {**data, "devices": devices | ({entry_id: lamp} if lamp else {})}

        if template_id in self._lamp(TEMPLATE_DEFAULTS, entry_id):
            await self.docs[TEMPLATE_DEFAULTS].update(change)

    def _lamp(self, key: str, entry_id: str) -> dict[str, Any]:
        lamp: dict[str, Any] = self.docs[key].data["devices"].get(entry_id, {})
        return lamp

    async def forget_entry(self, entry_id: str) -> None:
        """A removed lamp, or one that became another model, takes its defaults with it."""
        for document in self.docs.values():
            if entry_id in document.data["devices"]:
                await document.update(
                    lambda d: {**d, "devices": {k: v for k, v in d["devices"].items() if k != entry_id}}
                )


def catalogue_template(model: Model, template_id: str) -> dict[str, Any]:
    """The catalogue's version of a template the model's Studio lists."""
    prefix, _, identity = template_id.rpartition(":")
    if prefix == "template:music":
        return music_template(model, identity)
    if prefix == "template:video":
        return video_template(model, identity)
    if prefix == "template:native-diy":
        try:
            preset_id = int(identity)
        except ValueError as err:
            raise KeyError(f"{model.sku} has no editable template {template_id}") from err
        try:
            return layered_template(model, preset_id)
        except KeyError as err:
            raise KeyError(f"{model.sku} has no editable template {template_id}") from err
    raise KeyError(f"{model.sku} has no editable template {template_id}")


def _scene(model: Model, scene_id: int, effect_id: int) -> CatalogueScene:
    if model.scenes is None:
        raise EffectError(f"{model.sku} has no scene catalogue")
    found = [
        (key, scene)
        for key, scene in model.scenes.by_name.items()
        if scene.template == (scene_id, effect_id) and model.scenes.accepts(scene)
    ]
    if len(found) != 1:
        raise EffectError("scene is not in this lamp's catalogue")
    return found[0][1]


DATA_KEY: HassKey[Defaults] = HassKey(f"{DOMAIN}_defaults")


def get_defaults(hass: HomeAssistant) -> Defaults | None:
    return hass.data.get(DATA_KEY)


async def async_setup_defaults(hass: HomeAssistant) -> Defaults | None:
    """Load the saved defaults; if they cannot be read, effects run as the catalogue gives them."""
    defaults = Defaults(hass)
    try:
        await defaults.load()
    except (StorageError, OSError, UnsupportedStorageVersionError) as err:
        _LOGGER.exception("Saved effect defaults are unavailable (%s); effects run as catalogued", type(err).__name__)
        return None
    hass.data[DATA_KEY] = defaults
    return defaults
