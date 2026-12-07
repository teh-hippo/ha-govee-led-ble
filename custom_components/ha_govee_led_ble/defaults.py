"""Each lamp's saved defaults for its named effects: the user's own version of a scene, or of a music or video mode.

The integration owns them per lamp and applies them whether or not Effect Studio is on; Studio only edits them
(architecture §4, what a named effect means on a lamp).
"""

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import UnsupportedStorageVersionError
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .effects.compiler import compile_content
from .models.vocab import Model
from .runtime.intents import Intent, MusicIntent, Scene, VideoIntent
from .storage import FIRST, Document, Spec, StorageError, accept

_LOGGER = logging.getLogger(__name__)

SCENE_DEFAULTS = f"{DOMAIN}.native_scene_defaults"
TEMPLATE_DEFAULTS = f"{DOMAIN}.catalogue_template_defaults"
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
