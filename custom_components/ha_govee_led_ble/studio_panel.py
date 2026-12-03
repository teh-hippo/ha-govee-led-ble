"""The Effect Studio sidebar panel, its static assets and the per-device deep link."""

import json
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import CONF_MODEL, CONF_REGISTER_EFFECT_STUDIO, DOMAIN
from .effect_contracts import EDITOR_API_VERSION, EDITOR_ASSET_VERSION, EFFECT_COMPILER_VERSION, EFFECT_SCHEMA_VERSION
from .effect_names import supported_categories
from .models.registry import MODELS, resolve_model

PANEL_PATH = "ha-govee-led-ble"
STATIC_URL = f"/{DOMAIN}_static"
_STATIC = Path(__file__).parent / "frontend"
_FALLBACK = f"{STATIC_URL}/editor.js"
_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_editor_static_registered")


def editor_url(config_entry_id: str) -> str:
    return f"homeassistant://{PANEL_PATH}/editor/{config_entry_id}"


def _module_url() -> str:
    """The packaged bundle when its manifest matches these contract versions, else the fallback page."""
    try:
        manifest = json.loads((_STATIC / "manifest.json").read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, json.JSONDecodeError:
        return _FALLBACK
    expected = {
        "asset_version": EDITOR_ASSET_VERSION,
        "api_version": EDITOR_API_VERSION,
        "effect_schema_version": EFFECT_SCHEMA_VERSION,
        "compiler_version": EFFECT_COMPILER_VERSION,
        "chunks": [],
        "bootstrap": "effect-studio-bootstrap.js",
    }
    if not isinstance(manifest, dict) or any(manifest.get(key) != value for key, value in expected.items()):
        return _FALLBACK
    if not (_STATIC / "effect-studio-bootstrap.js").is_file() or not (_STATIC / "editor-loader.js").is_file():
        return _FALLBACK
    return f"{STATIC_URL}/editor-loader.js?asset_version={EDITOR_ASSET_VERSION}"


def studio_visible(hass: HomeAssistant, excluding: str | None = None) -> bool:
    """Some enabled entry keeps Studio registered and its model has Studio categories."""
    return any(
        entry.entry_id != excluding
        and entry.disabled_by is None
        and entry.options.get(CONF_REGISTER_EFFECT_STUDIO, True)
        and (sku := resolve_model(entry.data.get(CONF_MODEL))) is not None
        and bool(supported_categories(MODELS[sku]))
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


async def async_update_panel(hass: HomeAssistant, *, studio: bool, excluding: str | None = None) -> None:
    if hass.is_stopping:
        return
    if not studio_visible(hass, excluding):
        frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)
        return
    if not hass.data.get(_REGISTERED):
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(_STATIC), cache_headers=False)])
        hass.data[_REGISTERED] = True
    module_url = await hass.async_add_executor_job(_module_url) if studio else _FALLBACK
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Govee Effect Studio",
        sidebar_icon="mdi:palette",
        sidebar_default_visible=True,
        frontend_url_path=PANEL_PATH,
        config={
            "configuration_path": f"/config/integrations/integration/{DOMAIN}",
            "_panel_custom": {
                "name": "ha-govee-led-ble-editor",
                "module_url": module_url,
                "embed_iframe": False,
                "trust_external": False,
            },
        },
        require_admin=False,
        show_in_sidebar=True,
        update=True,
    )
