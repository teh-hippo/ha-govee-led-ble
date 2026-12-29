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
from .effects.content import canonical_hash
from .effects.scenes import contents_edited
from .effects.templates import layered_template, music_template, native_template, own_templates, video_template
from .models.catalogue import Scene as CatalogueScene
from .models.editing import EffectError
from .models.product import Resolved
from .runtime import intents
from .runtime.intents import Intent, MusicIntent, NativeEffect, Scene, VideoIntent
from .storage import Document, Spec, StorageError

_LOGGER = logging.getLogger(__name__)

SCENE_DEFAULTS = f"{DOMAIN}.native_scene_defaults"
TEMPLATE_DEFAULTS = f"{DOMAIN}.catalogue_template_defaults"
MAX_TEMPLATES_PER_LAMP = 64

STORES: dict[str, Spec] = {
    SCENE_DEFAULTS: (1, 0, {"devices": {}}),
    TEMPLATE_DEFAULTS: (1, 1, {"devices": {}}),
}


class Defaults:
    def __init__(self, hass: HomeAssistant) -> None:
        self.docs = {key: Document(hass, key, spec) for key, spec in STORES.items()}

    async def load(self) -> None:
        for document in self.docs.values():
            await document.load()

    def scene(self, entry_id: str, scene_id: int, effect_id: int) -> dict[str, Any] | None:
        found: dict[str, Any] | None = self._lamp(SCENE_DEFAULTS, entry_id).get(f"{scene_id}:{effect_id}")
        return found

    def template(self, entry_id: str, template_id: str) -> dict[str, Any] | None:
        found: dict[str, Any] | None = self._lamp(TEMPLATE_DEFAULTS, entry_id).get(template_id)
        return found

    def saved(self, entry_id: str, model: Resolved, intent: Intent) -> Intent | None:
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

    def check_template(self, model: Resolved, template_id: str, content: Mapping[str, Any]) -> bool:
        """Validate a template without changing the lamp or filling its omitted fields."""
        if not template_id.startswith(("template:music:", "template:video:")):
            raise EffectError("only music and video templates keep per-lamp defaults")
        catalogue = catalogue_template(model, template_id)
        if any(content.get(key) != catalogue.get(key) for key in ("kind", "mode")):
            raise EffectError("the default is not a version of this template")
        compiled = compile_content(model, content)
        steps = (
            intents.check_video(model, compiled.intent)
            if isinstance(compiled.intent, VideoIntent) and model.video is not None and model.video.fresh
            else intents.steps(model, compiled.intent)
        )
        for step in steps:
            intents.frames(model, step, defer_edges=True)
        return canonical_hash(content) != canonical_hash(catalogue)

    async def set_template(
        self, entry_id: str, model: Resolved, template_id: str, content: Mapping[str, Any], updated_at: str
    ) -> bool:
        """Save the user's own version of a catalogue template, one the lamp runs; one equal to the catalogue's
        removes it instead. Whether a default is now kept."""
        if not self.check_template(model, template_id, content):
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
        model: Resolved,
        scene_id: int,
        effect_id: int,
        content: Mapping[str, Any],
        updated_at: str,
        *,
        check: Callable[[Intent], object] | None = None,
    ) -> bool:
        """Save the settings the scene offers when they differ from the catalogue's."""
        scene = _scene(model, scene_id, effect_id)
        if content.get("template") != {"scene_id": scene_id, "effect_id": effect_id}:
            raise EffectError("scene content is not for this catalogue entry")
        speed = content.get("speed_index")
        if speed is not None and not scene.accepts_speed(speed):
            raise EffectError("scene speed index is outside its catalogue range")
        if contents_edited(model, content, scene):
            raise EffectError("a scene with edited contents is saved as a new scene")
        intent = compile_content(model, content).intent
        for step in intents.steps(model, intent):
            intents.frames(model, step)
        if isinstance(intent, Scene):
            body = intent.body if intent.body is not None else scene.param
        elif isinstance(intent, NativeEffect) and intent.scene:
            body = model.native_families[intent.family].to_catalogue(intent.body.upload())
        else:
            raise EffectError("scene content did not compile as a scene")
        if check is not None:
            check(intent)
        colour = content.get("colour_offset")
        assert model.scenes is not None
        if (offered := model.scenes.recolouring) is not None and colour == offered.start:
            colour = None
        if body == scene.param and speed in (None, scene.speed_default) and colour is None:
            await self.reset_scene(entry_id, scene_id, effect_id)
            return False
        record = {
            "config_entry_id": entry_id,
            "scene_id": scene_id,
            "effect_id": effect_id,
            "speed_index": speed,
            "colour_offset": colour,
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

    def saved_scene(self, entry_id: str, key: str, scene: CatalogueScene) -> Scene | None:
        """Resolve a scene's saved body and speed."""
        record = None if scene.template is None else self.scene(entry_id, *scene.template)
        if record is None:
            return None
        speed = record.get("speed_index")
        return Scene(
            key,
            speed if scene.accepts_speed(speed) else None,
            bytes.fromhex(record["canonical_body"]),
            record.get("colour_offset"),
        )

    async def reset_scene(self, entry_id: str, scene_id: int, effect_id: int) -> None:
        identity = f"{scene_id}:{effect_id}"

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {key: value for key, value in data["devices"].get(entry_id, {}).items() if key != identity}
            devices = {key: value for key, value in data["devices"].items() if key != entry_id}
            return {**data, "devices": devices | ({entry_id: lamp} if lamp else {})}

        await self.docs[SCENE_DEFAULTS].update(change)

    async def reset_template(self, entry_id: str, template_id: str) -> None:
        """Forget the user's own version: the next run takes the catalogue's."""

        def change(data: dict[str, Any]) -> dict[str, Any]:
            lamp = {k: v for k, v in data["devices"].get(entry_id, {}).items() if k != template_id}
            devices = {k: v for k, v in data["devices"].items() if k != entry_id}
            return {**data, "devices": devices | ({entry_id: lamp} if lamp else {})}

        await self.docs[TEMPLATE_DEFAULTS].update(change)

    def _lamp(self, key: str, entry_id: str) -> dict[str, Any]:
        lamp: dict[str, Any] = self.docs[key].data["devices"].get(entry_id, {})
        return lamp

    async def forget_entry(self, entry_id: str) -> None:
        """A removed lamp, or one that became another model, takes its defaults with it, including any a save
        already under way is about to store."""
        for document in self.docs.values():
            await document.update(lambda d: {**d, "devices": {k: v for k, v in d["devices"].items() if k != entry_id}})


def catalogue_template(model: Resolved, template_id: str) -> dict[str, Any]:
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
    if (own := own_templates(model).get(template_id)) is not None:
        return own
    return native_template(model, template_id)


def _scene(model: Resolved, scene_id: int, effect_id: int) -> CatalogueScene:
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
