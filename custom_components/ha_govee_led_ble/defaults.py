"""Each lamp's saved defaults for its named effects: the user's own version of a scene, or of a music or video mode.

The integration owns them per lamp and applies them whether or not Effect Studio is on; Studio only edits them
(architecture §4, what a named effect means on a lamp).
"""

import logging
from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .effects.compiler import compile_content, facts
from .effects.content import EffectError, canonical_hash
from .models.vocab import Model
from .runtime.intents import Intent, MusicIntent, Scene, VideoIntent
from .storage import FIRST, Document, Spec, StorageError, accept

_LOGGER = logging.getLogger(__name__)

SCENE_DEFAULTS = f"{DOMAIN}.native_scene_defaults"
TEMPLATE_DEFAULTS = f"{DOMAIN}.catalogue_template_defaults"
MAX_TEMPLATES_PER_LAMP = 64
_STORES: dict[str, Spec] = {
    key: (*FIRST, accept(FIRST), {"devices": {}}) for key in (SCENE_DEFAULTS, TEMPLATE_DEFAULTS)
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
            case Scene(key) if model.scenes is not None and (found := model.scenes.by_name.find(key)) is not None:
                scene = found[1]
                record = None if scene.template is None else self.scene(entry_id, *scene.template)
                if record is None:
                    return None
                speed = record.get("speed_index")
                speed = speed if speed in range(scene.speed_options) else None
                return Scene(key, speed, bytes.fromhex(record["canonical_body"]))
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
        catalogue = catalogue_template(model, template_id)
        if any(content.get(key) != catalogue.get(key) for key in ("kind", "model", "mode")):
            raise EffectError("the default is not a version of this template")
        compile_content(model, content)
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
    found = next((t for t in facts(model)["catalogue"]["templates"] if t["id"] == template_id), None)
    if found is None:
        raise KeyError(f"{model.sku} has no template {template_id}")
    content: dict[str, Any] = found["content"]
    return content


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
