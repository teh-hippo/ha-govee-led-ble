"""The Effect Studio sidebar panel, its static assets and the per-device deep link."""

from hashlib import sha256
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..const import CONF_MODEL, CONF_REGISTER_EFFECT_STUDIO, DOMAIN
from ..effect_names import every_category
from ..models.registry import MODELS, resolve_model

PANEL_PATH = "ha-govee-led-ble"
STATIC_URL = f"/{DOMAIN}_static"
_STATIC = Path(__file__).parents[1] / "frontend"
_FALLBACK = f"{STATIC_URL}/editor.js"
_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_editor_static_registered")


def editor_url(config_entry_id: str) -> str:
    return f"homeassistant://{PANEL_PATH}/editor/{config_entry_id}"


def _module_url() -> str:
    try:
        digest = sha256((_STATIC / "effect-studio-bootstrap.js").read_bytes()).hexdigest()[:8]
    except OSError:
        return _FALLBACK
    return f"{STATIC_URL}/effect-studio-bootstrap.js?v={digest}"


def studio_visible(hass: HomeAssistant, excluding: str | None = None) -> bool:
    """Some enabled entry keeps Studio registered and its model has Studio categories."""
    return any(
        entry.entry_id != excluding
        and entry.disabled_by is None
        and entry.options.get(CONF_REGISTER_EFFECT_STUDIO, True)
        and (sku := resolve_model(entry.data.get(CONF_MODEL))) is not None
        and bool(every_category(MODELS[sku]))
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


async def async_update_panel(hass: HomeAssistant, *, studio: bool, excluding: str | None = None) -> None:
    if hass.is_stopping:
        return
    if not studio_visible(hass, excluding):
        frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)
        return
    if not hass.data.get(_REGISTERED):
        hass.data[_REGISTERED] = True
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(_STATIC), cache_headers=True)])
    module_url = await hass.async_add_executor_job(_module_url) if studio else _FALLBACK
    if not studio_visible(hass, excluding):  # another entry changed while this one waited
        return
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
