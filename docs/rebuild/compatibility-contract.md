# 8.0 rebuild compatibility contract

Captured from `master` @ `7c8d2f9e` (manifest `8.0.0-rc.77`) before the backend rebuild.
Goal: an existing install upgrades to the rebuilt backend with **no user migration**: same config entries, entity registry rows, entity IDs, automations, services and saved Studio content. DreamView handover is dropped (§5).

Paths are relative to `custom_components/ha_govee_led_ble/` unless prefixed.
**Keep** = must stay byte/semantically identical. **Free** = may change, provided the condition in the note holds.

Golden rule for tests: seed **real `master` artefacts** (config entry dicts, entity registry rows, `hass_storage` documents, restore-state rows) captured once from this commit into `tests/fixtures/compat/`, then assert the rebuild loads them unchanged. Use the `hass_storage` fixture, `MockConfigEntry`, `mock_restore_cache[_with_extra_data]`, `entity_registry`/`device_registry` fixtures and syrupy `snapshot` from `pytest-homeassistant`.

---

## 1. Config entries

### 1.1 Identity

| Item | Current value | Source | Contract | Test idea |
| --- | --- | --- | --- | --- |
| Domain | `ha_govee_led_ble` | `manifest.json`, `const.py:57` | Keep. Everything (registries, storage keys, services, WS types, panel) is keyed on it. | Assert `DOMAIN` and `manifest["domain"]`. |
| `VERSION` | `8` (no `MINOR_VERSION`, so minor `1`) | `config_flow.py:60` | Keep `8`/`1`. Bumping means HA calls `async_migrate_entry` for every entry, and a downgrade to `rc.77` then fails with "migration error". Raise it only with a migration that is a no-op for current data. | `MockConfigEntry(version=8)` sets up without calling migrate. |
| `unique_id` | BLE MAC **upper-case, colon-separated** (`AA:BB:CC:DD:EE:FF`) | `config_flow.py:78` (`discovery_info.address.strip().upper()`), `config_flow.py:52-56,100` (manual entry normalises to the same format) | Keep. It is also the device identifier and the source of every entity unique_id. | Parametrised: discovery and manual `aa-bb-…`/`aabb…` produce the same unique_id. |
| `title` | `f"Govee {model}"` | `config_flow.py:201`, reconfigure `:233`, auto-migrate `__init__.py:206-208` | Keep the format for new entries. Never rewrite a title the user customised (current code rewrites only when it still equals `Govee {old_model}`). | Model migration keeps a custom title. |

### 1.2 `entry.data` (immutable device facts)

| Key | Type | Present when | Source |
| --- | --- | --- | --- |
| `model` | `str`, exact SKU key of `MODEL_PROFILES` (e.g. `"H6199"`) | always | `const.py:58`, `config_flow.py:80,118,165` |
| `h6102_app_firmware` | `str` dotted-decimal (`"1.03.01"`); short forms such as `3.2.2` may exist from older RCs | H6102 `configured_identity` step, only when supplied | `const.py:59`, `config_flow.py:142-161` |
| `h6102_app_hardware` | `str` dotted-decimal | as above | `const.py:60` |
| `h6102_pact` | `str` in `{"10/1","10/2","1/1","1/2"}` | as above | `const.py:61`, `const.py:3594-3599` |

There is no `address` key: the MAC lives only in `unique_id`.
`model` is read through `resolve_model()` (`const.py:6279`: strip and upper-case, then require a `MODEL_PROFILES` key).
**Keep** all four keys and their value formats. Stored short-form firmware must stay loadable; it is only rejected when re-entered (`config_flow.py:143-146`).
Test idea: set up an H6102 entry with each protocol ID value and with the legacy short firmware `3.2.2`, and assert setup succeeds.

### 1.3 `entry.options`

| Key | Type / values | Default when absent | Written by | Read by |
| --- | --- | --- | --- | --- |
| `register_effect_studio` | `bool` | `True` | `config_flow.py:199,305` | `__init__.py:119,303` (panel visibility and device `configuration_url`) |
| `effect_categories` | `list[str]` ⊆ `video, scenes, effects, multi_layered, reactive, advanced` (stored in `supported_effect_categories()` order) | all supported categories | `config_flow.py:306`, migrate `__init__.py:244` | `const.py:6340` (intersected with supported categories; a non-list value means the default) |
| `prefix_effect_names` | `bool` | `False` (only `is True` counts) | `config_flow.py:307` | `const.py:6347` |
| `always_include_custom_effects` | `bool` | `False` (only `is True` counts) | `config_flow.py:308` | `const.py:6351` |
| `connection_mode` | `"release"` \| `"hold"` | `"release"` | `config_flow.py:310` (state-readable models only) | `__init__.py:305` |
| `show_experimental_feedback` | `bool` | `True` | `config_flow.py:312` (Experimental models with `confirmation_issue`, the only ones Studio shows it for) | `effect_websocket.py:286` |
| `effect_families` (legacy) | `list[str]` ⊆ `scenes, music, video` | n/a | none (retired) | `const.py:6380`, used only when `effect_categories` is absent; dropped on save/migrate `config_flow.py:303`, `__init__.py:191,243` |
| `experimental` (legacy, entry v<2) | any | n/a | none | dropped by `async_migrate_entry` `__init__.py:234-235` |

**Keep:** every key, type and default above, including the precedence `effect_categories` > `effect_families` > profile default.
**Free:** the options-flow form layout. The field keys are user-visible only through translations; keep the step id `init`.
Test idea: parametrise `MockConfigEntry(options=…)` over {empty, legacy `effect_families` only, categories plus extra unknown category, non-list categories} and snapshot the resolved coordinator settings.

### 1.4 Flows

| Step id | Produces / effect | Source |
| --- | --- | --- |
| `bluetooth` | Abort `not_supported` unless `model_from_ble_name()` (`const.py:98,6284`) matches. Sets unique_id and aborts `already_configured` if taken. Title placeholder `{name: model}` (no MAC). | `config_flow.py:74-83` |
| `bluetooth_confirm` | Empty form, placeholder `model`. | `:85-92` |
| `user` | Fields `address` (str) and `model` (`vol.In(MODEL_PROFILES)`). Errors: `address: invalid_address`, `base: model_mismatch \| cannot_connect \| unknown`. Validates with a live BLE connect. | `:94-119,238-249` |
| `configured_identity` (H6102 only, `policy.step_id`) | Optional `h6102_app_firmware`, `h6102_app_hardware`, `h6102_pact`. Errors `invalid_firmware`, `invalid_hardware`, `invalid_pact`. | `:136-166,265-288` |
| `experimental` | Info form for `SupportQuality.EXPERIMENTAL` models with placeholder `feedback_url = https://github.com/teh-hippo/ha-govee-led-ble/issues/{confirmation_issue}`. | `:176-188` |
| `effect_studio` | Only if the model has effect categories: `register_effect_studio` (default True). Creates the entry with `data` and `options={register_effect_studio}`. | `:190-201` |
| `reconfigure` | Field `model`. Abort `model_mismatch` if advertised model differs. Clears all configured-identity keys, then re-adds the new identity. On a model change, drops options `effect_categories`, `effect_families`, `prefix_effect_names`, `always_include_custom_effects` (and `connection_mode` if not readable); reconfiguring to the same model keeps them. On a model change, deletes per-entry scene defaults, template defaults, active workspace and device cache. `async_update_reload_and_abort` with title `Govee {model}`. | `:121-134,203-236` |
| options `init` | Aborts `not_supported` (unknown model) or `no_options`. `OptionsFlowWithReload`. | `:291-341` |

**Keep:** the names of step ids, abort reasons and error keys (they are translation keys; see §7), and the stored outputs. A step, abort or error the rebuild does not have yet (H6102's `configured_identity`, `no_options`) returns under the same name with its feature, not before.
**Free:** internal flow code.
Test idea: extend `tests/test_config_flow.py` with a snapshot of `result["data"]`, `result["options"]` and `result["title"]` for each path.

### 1.5 Migration and setup-time rewriting

| Path | Behaviour | Source | Contract |
| --- | --- | --- | --- |
| `async_migrate_entry` | For any entry with version ≠ 8: drop `experimental` (if v<2); resolve `model` from data, else from the first SKU contained in the upper-cased title; then drop `effect_families` and `setdefault` `effect_categories` (all supported), `prefix_effect_names=False`, `always_include_custom_effects=False`; set `version=8`. Always returns True. | `__init__.py:232-248` | Keep verbatim. v1–v7 entries may still exist in the field. |
| Advertised-model auto-migration in `async_setup_entry` | If the last connectable advertisement resolves to a different supported SKU: rewrite `model`, prune identity keys the new model does not use, drop `effect_families`, filter `effect_categories` (falls back to defaults), drop `connection_mode` if not readable, update the title if it was default, update the device registry `model` (and `name` if default), and clear per-entry effect stores. | `__init__.py:175-224,285-295` | Keep behaviour. It writes into the device registry. |
| Unsupported model | Repair issue `unsupported_model_{entry_id}` (ERROR, `translation_key=unsupported_model`, placeholder `model`). Setup returns False. | `__init__.py:99-100,273-284` | Keep the issue id format so stale issues are cleared (`:296,407`). |

Test idea: golden entries v1 (`experimental` option, model only in the title "Govee H6199 Lamp"), v7 (`effect_families` only) and v8; snapshot the entry after setup.

---

## 2. Device and entities

### 2.1 Device registry

`coordinator.py:429-442`: `identifiers={("ha_govee_led_ble", <unique_id upper-case with colons>)}`. Master registers no `connections`; the rebuild adds `{("bluetooth", <address>)}` (8.0 decision: the address is already the identifier, and the connection links the device into HA's Bluetooth views).
Other fields: `name="Govee {model}"`, `manufacturer="Govee"`, `model="{model}"` or `"{model} (Experimental)"`, `model_id=model`, `sw_version`/`hw_version` from device reads, and `configuration_url="homeassistant://ha-govee-led-ble/editor/{entry_id}"` when Studio is registered and supported (`editor.py:64-66`, `__init__.py:302-304`).

| Item | Contract |
| --- | --- |
| identifiers tuple | **Keep.** Changing it orphans the device and breaks device-trigger automations and area assignments. Adding the Bluetooth `connections` entry keeps the identifier, so nothing is orphaned. |
| name | Keep for new devices. User renames live in `name_by_user` and are untouched. |
| model, model_id, sw/hw, configuration_url | Free in format, but keep the editor deep-link path (see §6.3). |

Test: set up an entry, then `device_registry.async_get_device({(DOMAIN, "AA:BB:…")})` matches a snapshot.

### 2.2 Entity unique_ids and names

Every entity uses `_attr_has_entity_name = True` (`entity.py:24`). `addr = unique_id.replace(":", "").lower()` gives 12 lower-case hex digits (`const.py:6274-6276`).
Entity IDs are persisted in the entity registry against `(platform, domain, unique_id)`. They survive name or translation changes, but **any unique_id change creates a new entity (`_2` suffix) and orphans the old one**, which breaks every automation, dashboard and history reference.

| Platform | Entity / class | unique_id | translation_key → English name | Category / defaults | Exists when (re-evaluated on every coordinator update; added once) | Source |
| --- | --- | --- | --- | --- | --- | --- |
| light | Main `GoveeBLELight` | `{addr}` | none, `_attr_name=None` (entity_id `light.govee_<model>`) | none | always | `light.py:249-260,275-287` |
| light | Source `GoveeBLESourceLight` | `{addr}_{source.key}` | key ∈ `aurora, coarse_aurora, fine_aurora, stars, top, middle, side, bottom, source_0, source_1, left_bar, right_bar, pole, base, panel, ring` | none | `native_presentation_profile.light_sources` | `light.py:263-272`, `light_source.py:27-35` |
| switch | `GoveeBLEControlSwitch` | `{addr}_{suffix}`; suffix = control **except** `local_sound_enabled`→`local_sound_mode` and `local_sound_playback`→`local_sound_enabled` | control name (see `strings.json` `entity.switch`) | CONFIG. `NATIVE_ZONE_CONTROLS` (`*_enabled` zone switches, `const.py:507-520`) have no category and are **hidden by default**. Local-sound switches have no category. | `boolean_controls` ∪ `low_blue_light` (if supported) ∪ `projector_star_flicker`, `projector_star_movement` (projector) ∪ `local_sound_playback` (if `local_sound_options`) | `switch.py:24-65` |
| select | `GoveeBLEControlSelect` | `{addr}_{strip_direction\|camera_position\|gradient}` | same | CONFIG, **disabled by default** | camera controls `SUPPORTED` | `select.py:52-54,122-131` |
| select | Configured strings | `{addr}_configured_strings` (same unique_id even when translation key is `configured_bulbs`) | `configured_strings` or `configured_bulbs` (profile `configured_geometry_translation_key`) | CONFIG | `configured_string_counts` | `select.py:49-51,164-170` |
| select | Power-on behaviour | `{addr}_power_on_behaviour` | `power_on_behaviour`; options `previous, on, off` | CONFIG, **hidden by default** | `supports_power_on_behaviour` | `select.py:46-48,195-203` |
| select | Projector pattern | `{addr}_projector_aurora_pattern` | same | none | `projector_grammar` | `select.py:43-45,62-69` |
| select | Local sound | `{addr}_local_sound` | same | none | `local_sound_options` | `select.py:40-42,91-96` |
| number | Low-blue-light level | `{addr}_low_blue_light_level` | same | CONFIG | `supports_low_blue_light` | `number.py:44-46,72-74` |
| number | Ripple speed | `{addr}_ripple_speed` | same, 0–100 | none | `supports_ripple_speed` | `number.py:47-49,91-93` |
| number | Projector levels | `{addr}_projector_{aurora_movement\|aurora_effect_speed\|star_flicker_speed\|star_movement_speed}` | same, 0–100 | none | `projector_grammar` | `number.py:20-25,38-42,109-115` |
| number | Local volume | `{addr}_local_volume` | same, `%` | none | `local_volume_range` | `number.py:35-37,129-131` |
| button | Refresh installation | `{addr}_refresh_installation` | same | CONFIG | `supports_ic_refresh` | `button.py:29-44` |
| button | Initialise projector | `{addr}_initialise_projector` | same | CONFIG | `projector_grammar` | `button.py:26-28,58-64` |
| sensor | Camera status | `{addr}_camera_status` | same; ENUM `absent, healthy, incompatible, unknown` | DIAGNOSTIC | profile has `camera_control_policy` **and** camera controls `SUPPORTED` | `sensor.py:18-49` |

Number unique_ids are built from `self.translation_key` (`number.py:60`), so renaming a translation key changes the unique_id. The two must be decoupled in the rebuild.
**Keep:** every unique_id string, the platform each entity lives on, the default-disabled/hidden flags (registry rows store `disabled_by`/`hidden_by=integration` at first creation only, so changing them later affects new installs only) and the select/sensor option strings (automations compare states).
**Free:** class layout, the lazy-add mechanism, and translation *names* (they affect only friendly names and new entity_ids).
Test idea: for every profile in `MODEL_PROFILES` (with each projector, camera or identity revision qualified), set up the entry and snapshot `sorted((e.domain, e.unique_id, e.translation_key, e.entity_category, e.disabled_by, e.hidden_by) for e in er.async_entries_for_config_entry(...))`. One golden snapshot per SKU.

### 2.3 Legacy-entity cleanup (registry writes at setup)

`__init__.py:56-93,142-172` removes registry rows of this entry whose unique_id ends with any of the 36 legacy suffixes (`_active_mode`, `_music_mode`, `_scene_speed`, `_white_balance*`, `_video_*`, …). It also removes profile-unsupported `_gradual/_limit/_power_off_memory/_left_bar_enabled/_middle_enabled/_right_bar_enabled`, `_configured_strings` (when there is no strings geometry) and camera suffixes not retained by the profile.
`__init__.py:251-264` raises repair issue `music_mode_replaced` (WARNING, placeholder `old` = entity_id) if `select` `{addr}_music_mode` still exists.
**Keep** both. The suffix list doubles as a deny-list: the rebuild must never create a unique_id ending in one of them, because it would be deleted on the next start. Note that `_middle_enabled` is in the profile-conditional set while `middle_enabled` is also a live zone switch.
Test: seed a registry with each legacy suffix and assert removal and survival per profile.

### 2.4 Light state attributes and restore-state

| Item | Value | Source | Contract |
| --- | --- | --- | --- |
| `effect_list` | `["off", ("Custom")?, *display_labels]`; `[]` (and no EFFECT feature) when the model has no categories | `light.py:490-505` | **Keep labels.** Automations call `light.turn_on effect: <label>`. |
| Effect label algorithm | Built-ins come from `MODEL_SCENE_LABELS` (`scene_catalogues/*.json`), video modes `.title()`, music `Music: X`→`X`; saved items use `item.name`. Category labels `Scene/Video/Effect/Multi-Layered/Reactive/Advanced`. Collision rules add `[Category]`, `[Category, Built-in\|Saved]` and `, id[:8]`; prefix mode `Category: X`. Sort order differs with prefixes. | `effect_selector.py:33-200,280-578` | Keep output. **Aliases deferred** (known problems, migration): legacy `Scene: X`, `X [Scene]`, `Scene: X [Built-in]`, `Music: X`, `X [Reactive]`, `Reactive: X`, `Video: X`, legacy music slugs (`LEGACY_MUSIC_MODE_SLUGS`) and `legacy_scene_catalogue_sku` labels. Names are normalised by `normalise_effect_name`. |
| Reserved names | `off`, `Custom`, and every built-in alias of every model | `effect_selector.py:563-578` | Keep, or a previously rejected saved name becomes ambiguous. |
| `extra_state_attributes` | `unconfirmed_state_fields` (sorted list, only if any), `unknown_scene_code`, and for segment models `segment_colors` (list of `[r,g,b]` or null), `segment_brightness` (list or null), `segment_state_source` | `light.py:507-531` | Keep names and shapes; templates and recorder history use them. |
| Restore (last state) | Reads `brightness`, `effect`, `color_mode`, `rgb_color`, `color_temp_kelvin`, `unconfirmed_state_fields`, `segment_colors`, `segment_brightness` | `light.py:570-580,754-830` | Keep reading these keys (the restore cache from the old version is used on the first boot after upgrade). |
| Restore (extra data) | `{"color_mode": "rgb"\|"color_temp", "rgb_color": [r,g,b]\|null, "color_temp_kelvin": int\|null}` | `light.py:161-174,534-545` | Keep the shape. |

Test idea: a golden `effect_list` snapshot per SKU × {prefix on/off} × {with and without one saved item named like a scene}. Use `mock_restore_cache_with_extra_data` with the shapes above and assert the restored `rgb_color`/`color_temp_kelvin`.

---

## 3. Services (all `ha_govee_led_ble.*`)

Registered in `async_setup` (`__init__.py:103-108`) via `register_device_light_service` (`light_service_dispatch.py:40-56`), which wraps `service.async_register_batched_platform_entity_service`.
Calls are de-duplicated per physical device: a source light delegates to its main light through `device_service_owner`. Responses are `{<main light entity_id>: result}` (`light_service_dispatch.py:14-37`).
All target `entity: {integration: ha_govee_led_ble, domain: light}`, except the `paint_segments`, `set_segment_color` and `set_segment_brightness` YAML targets, which omit `domain` (code still registers them for the `light` entity domain).

| Service | Fields (validator) | Response | Source |
| --- | --- | --- | --- |
| `set_installation_direction` | `value` req, `"2".."5"` (`installation_direction_value`) | none | `light_services.py:105-112`, `installation_controls.py:90` |
| `read_installation_controls` | none | **ONLY**: `{entity_id: {"installation_direction": int 2..5 \| null, "camera_health": "absent"\|"healthy"\|"incompatible"\|"unknown" \| raw}}` | `light_services.py:113-121`, `installation_controls.py:72-87` |
| `calibrate_strip` | `length_metres` req positive int; `final_ic_count` opt positive int | none | `light_services.py:124-131` |
| `swap_light_bars` | none | none | `:132` |
| `paint_segments` | `groups` req list(min 1) of `{segments: [int≥1], rgb_color: [byte,byte,byte]}`; `rgb_scale` opt 0–100, default 100 | none | `:76-87,133` |
| `set_segment_color` | `segments` req list (strings `"1".."15"` coerced), `color` req RGB | none | `:89-92,134` |
| `set_segment_color_temp` | `segments` req; `color_temp_kelvin` req positive int (str or int, not bool) | none | `:97-100,135` |
| `set_segment_brightness` | `segments` req; `brightness` 0–100, default 100 (was required; omitting it is now accepted) | none | `:93-96,136-140` |
| `apply_custom_effect` (only when the effect backend loaded) | exactly one of `effect` (str) or `effect_id` (str UUID); opt `diy_code` 0–65535, `diy_destination` 0–65535, `overwrite_confirmed` (must be `True`) | **OPTIONAL**: `{entity_id: DeploymentRecord.to_public_dict()}`, keys `operation_id, config_entry_id, diy_code, content_kind, target_mode, target_effect, phase, updated_at, item_id, item_version, source_kind, selector_label, source_origin_kind, source_origin_id, source_content_hash, error_code, progress_current, progress_total, verification_confidence, evidence_codes` | `effect_services.py:14-52`, `light.py:1629-1720`, `effect_deployments.py:1042-1064` |
| `replace_dreamview_group` | `members` req list(1..255) of `{cmd_ver: 0..255, address\|name, is_rgbic: bool, zones: [0..255](1..255)}` or `{cmd_ver, address\|name, mark: 0..255, area_num: 0..255}` | none | `dreamview_services.py:45-77` (**dropped**: groups are made in the reference, see §5) |
| `delete_dreamview_group` | none | none | `:78` (**dropped**: groups are made in the reference, see §5) |
| `read_dreamview_group` | none | **ONLY**: `{entity_id: {authored, authored_source:"local_request", membership_confirmed:false, membership_readback:"unavailable", last_write, observed{…, sample{sample_first,sample_second,unknown}}, missing_reads[], unsupported_reads[], unavailable_reads[], slot_identities:"unknown", …}}` | `dreamview_services.py:79`, `coordinator_dreamview.py:634-720` (**dropped**: groups are made in the reference, see §5) |
| `set_dreamview_switch` | `enabled` strict bool | none | `:80` |
| `set_dreamview_member_brightness` | `index` 0..255, `level` 0..100 | none | `:81-84` |
| `set_dreamview_same_brightness` | `enabled` | none | `:85` |
| `set_dreamview_member_connect` | `index` 0..255, `connected` | none | `:86-89` |
| `set_dreamview_saturation` | `saturation` 0..100 | none | `:90` |
| `set_dreamview_video_settings` | `apply_area` ∈ `all, part`; `content_mode` ∈ `game, movie` | none | `:91-94` |
| `set_dreamview_sample` (deprecated) | `sample_first`, `sample_second` 0..255 | none; raises repair `dreamview_sample_deprecated` | `:95-98,128-137` |
| `set_dreamview_sound_effects` | `enabled`, `softness` 0..100 | none | `:99-102` |

Errors: `ServiceValidationError(translation_key="invalid_control_request")` for bad input and `HomeAssistantError("device_command_failed")` for device failures (see §7).
**Keep:** names, field names, accepted value forms (including string segment numbers and the strict-bool checks), the response-support mode and response keys, the per-device de-duplication and the `entity_id` response keys.
**Free:** descriptions in `services.yaml`, unless a translation key changes.
Test idea: snapshot `hass.services.async_services_for_domain(DOMAIN)` names plus each `.schema` field set and `supports_response`; per-service golden `return_response=True` payloads with a faked coordinator.

---

## 4. Persistent storage (`.storage/`)

All stores use `private=True` and `atomic_writes=True`. Effect stores go through `HomeAssistantVersionedDocumentStore` (`effect_store.py:76-132`) with per-store migrate functions. The on-disk envelope is HA's standard `{"version", "minor_version", "key", "data"}`.
Load order and fail-open behaviour: `EffectBackend.async_create` (`effect_backend.py:41-65`). On `EffectStorageError`, `OSError` or `UnsupportedStorageVersionError`, Studio, the WS API and `apply_custom_effect` are **not registered** but lights keep working (`effect_setup.py:22-28`).

| Key (`ha_govee_led_ble.` + …) | Ver.minor | `data` shape | Item identity | Migrations accepted | Source |
| --- | --- | --- | --- | --- | --- |
| `effect_library` | **2.4** | `{"items": {<uuid>: LibraryItem}, "generation": int}` | `items` key == `item.id` | 1.0–1.1 (`resources/revisions/head_revision` → items), 2.0 (current library rewrite), 2.1–2.3 (blank-screen policy plus retired-item removal) | `effect_storage.py:49-51,195-260,336` |
| `effect_deployments` | **2.0** | `{"version": int, "records": {<operation_uuid>: DeploymentRecord}}` | key == `operation_id` | 1.0–1.3 (`revision`→`version`, `artifact_sha256`/`snapshot` → `source_*`) | `effect_deployments.py:63-65,1142,1541-1600` |
| `effect_device_cache` | **2.1** | `{"devices": {<entry_id>: ObservedDeviceState}}` | key == `config_entry_id` | 1.0–1.2 accepted as-is | `effect_identity.py:45-47,262-275,480-490` |
| `effect_user_state` | **2.1** | `{"users": {<hass_user_id>: {owner_id, recent_colours:[[r,g,b]], selected_config_entry_id, navigation:{…}}}}` | key == HA user id | 1.x (`preferences.section/selected_item_id` → `navigation`); strips `navigation.custom_category=="special-diy"` | `effect_user_state.py:32-34,76-82,161-222` |
| `native_scene_defaults` | **1.0** | `{"devices": {<entry_id>: {"<scene_id>:<effect_id>": {config_entry_id, scene_id, effect_id, updated_at, canonical_body(hex), content_hash, speed_index}}}}` | `f"{scene_id}:{effect_id}"` | ≤1.0 only | `effect_scene_defaults.py:33-35,67-76,184-222` |
| `catalogue_template_defaults` | **1.0** | `{"devices": {<entry_id>: {<template_id>: {config_entry_id, model, template_id, updated_at, content, content_hash}}}}`, one model per entry | `template_id`, canonicalised by `canonical_music_template_id` (`template:music:<slug>`) | ≤1.0 | `effect_template_defaults.py:40-42,80-88,195-243`, `music_protocol.py:246` |
| `active_effect_workspaces` | **1.0** | `{"devices": {<entry_id>: {config_entry_id, model, selector_label, content, content_hash, origin{kind,source_id}, observable_signature, updated_at, generation, confidence}}}` | key == `config_entry_id` | ≤1.0 | `effect_active_workspace.py:47-49,95-110,238-279` |
| `effect_migration_backup` | 1.0 | `{"documents": {<store key>: <raw file text> \| null}}` | n/a | if present at boot: **rolls back** all listed stores, then retries | `effect_migration.py:40-131` |
| `effect_drafts` (legacy) | any | legacy drafts | n/a | its presence forces migration; deleted on commit | `effect_migration.py:44,103-108,132-142` |
| `dreamview.claims` | 1 | `{"claims": {<member_entry_id>: {centre_entry_id, disabled_by_dreamview: bool, prior_disabled_by: str\|null, releasing?: true, rollback_claim?: {…}}}}` | member entry id | none | `coordinator_dreamview.py:92-129,463-470` (**dropped**: never read, see §5) |
| `dreamview.<centre_entry_id>` | 1 | `{"operation": "replace"\|"delete", "members": [{cmd_ver, address\|name, is_rgbic+zones \| mark+area_num}], "previous"?: {…}, "accepted"?: false}` | per centre entry | none | `coordinator_dreamview.py:342,363-365,427-458,543`, `dreamview.py:93-103` (**dropped**: never read, see §5) |

**LibraryItem** (`effect_domain.py:817-900`): `{schema_version: 2, id: uuid, version: int≥1, updated_at: iso, name, content: {kind, …}, content_hash, origin: {kind: authored|imported|catalogue_template|migrated, source_id}, extensions: {}, target_hint?: {model, segment_count}}`.
Content `kind` values (`effect_domain.py:1004-1183`, `effect_content_ids.py`): `static_rgb`, `h617a_painted`, `h617a_single`, `h617a_multi`, `palette_diy`, `h6179_single_diy`, `h6179_mixed_diy`, `music_profile`, `video_profile`, `native_effect`, `workshop`, `workshop_rgb`, `workshop_rgbic_v2`, `shared_scene_rgb`, `shared_scene_rgbic_v1`, `advanced`, `scene_builtin`, `scene_palette`, `scene_layered`, plus pass-through of unknown kinds (`:1183`).
Old content shapes are upgraded on read by `migrate_persisted_effect_content` and `migrate_effect_content_v1` (`effect_schema_migration.py`).

**DeploymentRecord** persisted keys (`effect_deployments.py:555-575,1013-1040`): the `to_public_dict` keys from §3 plus `compiler_version`, `prior_state{mode, projector_appearance, video_restore_controls, is_on, brightness_pct, brightness_pct_known, rgb_color, segment_kelvin, color_temp_kelvin, source_static_intents, static_rgb_known, static_colour_observed, static_gradual, panel_enabled, ring_enabled}`, `target_model` and `observable_signature`. `phase` ∈ `compiling, pending, uploading, activating, verifying, confirmed, applied, uncertain, recovering, failed, interrupted, unknown`. On load, `compiling` becomes `failed` (`home_assistant_restarted_before_write`) and `uploading`, `activating`, `verifying` and `recovering` become `uncertain` (`home_assistant_restarted`) (`:1142-1165`).

**ObservedDeviceState** (`effect_identity.py:262-275`): `{config_entry_id, mode, observed_at, confidence, diy_code, effect, native_mode, matched_operation_id, active_effect: {source_kind, selector_label, content_hash, origin{kind,source_id}, observable_signature, confidence, item_id, item_version} | null}`.

Lifecycle: per-entry records are deleted on entry removal (`__init__.py:395-406`) and on model change (`__init__.py:218-224`, `config_flow.py:226-230`).

| Contract | Detail |
| --- | --- |
| **Keep** | Every store key; the ability to read every listed (version, minor) including all legacy ones; library `items` and saved-item UUIDs (referenced by `apply_custom_effect effect_id`, deployments and active workspaces); entry-id keying; `scene_id:effect_id` and `template:music:<slug>` keys; content `kind` strings; the migration-backup rollback semantics (an interrupted 7.x→8 upgrade must still roll back cleanly). |
| **Never** | Write a higher major/minor than the rebuild can read **and** that `rc.77` can read, unless a downgrade is accepted. HA raises `UnsupportedStorageVersionError` on an unknown major, which disables Studio. |
| **Free** | In-memory models, validation limits (if not lowered below existing data), `effect_device_cache` contents (a derived cache, rebuildable), and deployment history beyond the latest record per entry (diagnostic only). |

Test idea: `tests/fixtures/compat/storage/*.json` contains one real file per key and version (library 1.1, 2.0, 2.3, 2.4; deployments 1.3, 2.0; user_state 1.x, 2.1; device_cache 1.2, 2.1; plus defaults, workspaces, DreamView and a leftover `effect_migration_backup`). Load each into `hass_storage`, set up, then assert the snapshot (`library_snapshot()`, effect_list, WS `library/list`) equals the golden output and that `hass_storage[key]` is unchanged for current-version documents.

---

## 5. DreamView and writes into other entries or HA internals

**Decision (8.0): DreamView member handover is dropped.** Groups are made in the reference and stored on the
lamp; the rebuild controls only the lamp that holds the group. Users remove member lamps from Home Assistant
themselves: a lamp takes one connection, so a member Home Assistant holds is left out of DreamView and nothing
breaks. The member disable, setup guard, restoration and private-API rows below, and the two DreamView stores
in §4, are not carried. A member that `rc.77` disabled stays disabled, which is what the user is asked to do
anyway; re-enabling it is theirs.

| Write | Detail | Source | Contract |
| --- | --- | --- | --- |
| Member entry disable | `replace_dreamview_group` resolves HA member entries by `unique_id` (upper-cased address) or by advertised name/title. It records a claim and calls `async_set_disabled_by(entry, ConfigEntryDisabler.USER)`. | `coordinator_dreamview.py:180-229,455-480,312-334` | Keep: claimed entries appear to users as "disabled by user". |
| Setup guard | `async_setup_entry` raises `ConfigEntryNotReady` for a claimed member and schedules the disable. | `__init__.py:269-270`, `coordinator_dreamview.py:312-334` | Keep. |
| Restoration | Delete, centre removal or orphaned claims re-enable entries whose `disabled_by_dreamview` is set and which are still `USER`-disabled; recovery runs at `async_setup` (`__init__.py:107`). | `coordinator_dreamview.py:232-309` | Keep, including resuming `releasing` claims written by `rc.77`. |
| Private HA API | Forces a save of `hass.config_entries._store` via `_data_to_save()` and re-reads `core.config_entries` to verify `disabled_by` persisted. | `coordinator_dreamview.py:132-158` | Free to replace, but the verify-before-BLE guarantee must hold. Fragile across HA versions. |
| Device registry | `async_update_device(model=…, name=…)` on advertised-model migration | `__init__.py:211-217` | Keep. |
| Entity registry | legacy removals (§2.3) | `__init__.py:169-172` | Keep. |
| Issue registry | `unsupported_model_{entry_id}`, `music_mode_replaced`, `dreamview_sample_deprecated` | `__init__.py:99,256,275`, `dreamview_services.py:129` | Keep the ids (otherwise stale issues are never deleted). |
| `hass.data["ha_govee_led_ble"]` | `effect_backend`, `dreamview_claims`, `dreamview_claims_lock`, `editor_static_registered` | `effect_setup.py:19`, `coordinator_dreamview.py:55-56`, `editor.py:32` | Free (process-local). |

Test idea: seed `dreamview.claims` with `{"<member>": {centre_entry_id:"<missing>", disabled_by_dreamview:true, prior_disabled_by:null, releasing:true}}` and a USER-disabled member entry; after `async_setup`, assert the member is re-enabled and the claim is removed. Extend `tests/test_h6099_dreamview.py`.

---

## 6. Effect Studio WebSocket API, contracts and panel

### 6.1 Commands

All commands are registered in `effect_websocket.py:1845-1878`; constants are in `effect_websocket_schema.py:19-51`. The prefix is `ha_govee_led_ble/editor/`. Commands are registered only when the effect backend loads.

| Type suffix | Required (+optional) fields | Admin | Kind |
| --- | --- | --- | --- |
| `info` | none | no | result `EditorApiInfo` (`effect_contracts.py:1485-1507`): `{api_version, effect_schema_version, compiler_version, integration_version, limits{effect_name, effect_document_bytes, devices, library_items, deployment_records, scene_catalogue_entries, preview_sequence}}` |
| `devices` | none | no | result list |
| `device` | `config_entry_id` (+`content`) | no | result |
| `device/subscribe` | `config_entry_id` | no | subscription |
| `custom/catalogue` | none | no | result |
| `scene/catalogue/list` | `config_entry_id` | no | result |
| `scene/catalogue/get` | `config_entry_id, scene_id, effect_id` | no | result |
| `scene/apply` | `config_entry_id, scene_id, effect_id` (+`speed_index`) | no | result |
| `scene/reset` | `config_entry_id, scene_id, effect_id` | **yes** | result |
| `scene/default/set` | `config_entry_id, scene_id, effect_id, content, updated_at` | **yes** | result |
| `template/default/get` | `config_entry_id, template_id` | no | result |
| `template/default/set` | `config_entry_id, template_id, content, updated_at` | **yes** | result |
| `template/default/reset` | `config_entry_id, template_id` | **yes** | result |
| `preview/session/close` | `session_id` | no | result |
| `music/edit_retained` | `config_entry_id, mode, expected_body_revision, parameters` (+`calm`) | no | result |
| `preview/apply_snapshot` | `session_id, sequence, config_entry_id, updated_at, name, content` (+`origin_kind`, `origin_id`, …) | no | result |
| `preview/apply_scene` | `session_id, sequence, config_entry_id, updated_at, scene_id, effect_id` (+`speed_index`, `persist_default=False`) | no | result |
| `preview/cancel` | `session_id` (+`config_entry_id`) | no | result |
| `preview/subscribe` | `session_id` | no | subscription |
| `preview/health/subscribe` | none | no | subscription |
| `preview/health/check` | `config_entry_id` | no | result |
| `library/list` / `library/subscribe` | none | no | result / subscription |
| `library/get` | `item_id` | no | result |
| `library/create` | `name, content` (+`layer_labels`) | **yes** | result |
| `library/update` | `item_id, name, content, expected_version, expected_updated_at` (+`layer_labels`) | **yes** | result |
| `library/overwrite` | `target_item_id, name, content, expected_version, expected_updated_at` (+`layer_labels`) | **yes** | result |
| `library/delete` | `item_id, expected_version, expected_updated_at` | **yes** | result |
| `library/name_status` | `name` (+`excluding_item_id`) | no | result |
| `deployment/subscribe` | none | **yes** | subscription |
| `user_state/get` | none | no | result |
| `user_state/update` | `navigation` (+`selected_config_entry_id`) | no | result |
| `apply` | `config_entry_id, item_id, expected_version, updated_at` (+`operation_id, diy_code, diy_destination_consent, live`) | no | result |
| `apply_snapshot` | `config_entry_id, name, content, updated_at` (+`origin_kind, origin_id, operation_id, diy_code, …`) | no | result |

Error codes (`connection.send_error`): `apply_failed, conflict, geometry_not_ready, invalid_format, limit_reached, name_conflict, not_found, reserved_name, reset_failed, save_failed, storage_unavailable, unauthorized, unsupported_model, preview_session_not_found, preview_session_unauthorized, preview_target_unavailable` (`effect_websocket.py:162-164,1927-1960`).
Non-admin access is policed per entity (`read`/`control` on the primary light; CONTRIBUTING "Effect Studio reads…").

**Contract: Free, as long as the frontend changes in lockstep.** The only consumer is the bundled panel, which ships in the same package.
Three things must hold. (a) Bump `EDITOR_API_VERSION` and `EDITOR_ASSET_VERSION` on any shape change, so a browser tab still running an old cached bundle detects the mismatch through `info` instead of silently corrupting data. (b) Keep the `info` command type and its `api_version` field as the permanent handshake. (c) Keep the non-admin permission model.
Test idea: keep `make fixtures` contract fixtures; add a test asserting that every registered `type` appears in `frontend/src/` and vice versa.

### 6.2 Contract constants (must match pairwise)

| Constant | Python | TS (`frontend/src/contracts.ts:1-4`) |
| --- | --- | --- |
| `EDITOR_API_VERSION` | 26 (`effect_contracts.py:30`) | 26 |
| `EDITOR_ASSET_VERSION` | 55 (`:31`) | 55 |
| `EFFECT_COMPILER_VERSION` | 13 (`:32`) | 13 |
| `EFFECT_SCHEMA_VERSION` | 2 (`effect_domain.py:76`) | 2 |
| `RELEASE_CAPABILITY_SCHEMA_VERSION` | 1 (`effect_contracts.py:33`) | n/a |
| `EFFECT_STUDIO_CATALOGUE_SCHEMA_VERSION` | 12 (`effect_catalogue.py:119`) | n/a |

`EFFECT_SCHEMA_VERSION` **must stay 2** (or be raised only with a read-side migration), because `LibraryItem.from_dict` rejects other versions (`effect_domain.py:91-93`).
`EDITOR_ASSET_VERSION` and `EDITOR_API_VERSION` must move **upward only** (cache busting).

### 6.3 Panel and static paths (`editor.py:23-114`)

| Item | Value | Contract |
| --- | --- | --- |
| Panel `frontend_url_path` | `ha-govee-led-ble` | **Keep**: users bookmark it, and the device `configuration_url` deep-links to `/ha-govee-led-ble/editor/<entry_id>`. |
| Deep-link route | `homeassistant://ha-govee-led-ble/editor/{config_entry_id}` | **Keep.** |
| Sidebar | title `Govee Effect Studio`, icon `mdi:palette`, `require_admin=False`, visible only if some enabled entry has `register_effect_studio` (default True) and a supported category (`__init__.py:111-139`) | Keep the visibility rule. Title and icon are free. |
| Custom element | `ha-govee-led-ble-editor` | Free (bundled), but keep it unique. |
| Static path | `/ha_govee_led_ble_static` → `frontend/` (`cache_headers=False`); module `editor-loader.js?asset_version=N` or fallback `editor.js`; bootstrap `effect-studio-bootstrap.js` selected by `frontend/manifest.json` version match | Free, provided the URL changes whenever assets do. |

Test: `tests/test_editor_panel.py`: assert `hass.data["frontend_panels"]["ha-govee-led-ble"]` url path and config, and that `editor_url()` matches.

---

## 7. Events, diagnostics, translations and manifest

| Item | Current | Contract | Test idea |
| --- | --- | --- | --- |
| Events fired | **None** (no `bus.async_fire` or dispatcher signals; only listens to `EVENT_HOMEASSISTANT_STOP`, `coordinator.py:384`, `effect_preview.py:554`) | Free to add; nothing to preserve. | Assert that no `ha_govee_led_ble_*` events are fired during setup and apply. |
| Diagnostics | `{"entry": {entry_id, unique_id, data, options}, "coordinator": {…}, "active_effect_state": …, "effect_deployment_diagnostics": …}`, with `REDACT_KEYS={"address","unique_id"}` and Studio fields redacted to `**REDACTED**` | `diagnostics.py:21,24-305`, `effect_diagnostics.py:26,270-370` | **Keep the redaction guarantee** (no MAC, no DreamView member identities, `dreamview.py:94`). Free top-level shape (support tooling only), but keep the `entry` block and `options`. | Snapshot diagnostics with `**REDACTED**` checks; assert the MAC string never appears in `json.dumps(diag)`. |
| Translations | `strings.json` = `translations/en.json` (identical). Keys: `config.step.{effect_studio, experimental, bluetooth, bluetooth_confirm, user, reconfigure, configured_identity}`, `config.error.{invalid_address, invalid_firmware, invalid_hardware, invalid_pact, cannot_connect, model_mismatch, unknown}`, `config.abort.{already_configured, no_options, not_supported}`, `options`, `entity.*` (see §2.2), `exceptions.{last_source, source_limit, source_brightness_unsupported, identity_not_ready, unsupported_model, unknown_effect, invalid_segments, kelvin_out_of_range, device_command_failed, recovery_not_ready, projector_recovery_not_ready, recovery_read_failed, live_recovery_not_observed, partial_command, camera_absent, camera_incompatible, invalid_control_request, invalid_custom_effect, effect_storage_unavailable, effect_apply_failed}`, `issues.{dreamview_sample_deprecated, music_mode_replaced, unsupported_model}`, `services.{set_dreamview_video_settings, set_dreamview_sample, paint_segments, set_segment_color, set_segment_brightness, apply_custom_effect}` | Keep **`entity.*` and `issues.*` key names** stable (entity keys are translation_keys on registry rows and feed number unique_ids). The rebuild carries only the keys its current entities and issues use; each returns unchanged with its platform or feature. Text is free. Exception keys are free but are referenced by code (`translation_key="configured_bulbs"` etc.), so hassfest catches drift. | Test that every `translation_key` used in code exists in `strings.json`, and that `strings.json == translations/en.json`. |
| Manifest | `domain` `ha_govee_led_ble`; `config_flow: true`; `integration_type: device`; `iot_class: local_polling`; `dependencies: [bluetooth_adapters, http, websocket_api]`; `requirements: [kaitaistruct==0.11]`; `loggers: [bleak, bleak_retry_connector]`; `version: 8.0.0-rc.77`; **384 `bluetooth` matchers** = 48 SKUs × `local_name` prefixes `ihoment_H`, `Govee_H`, `Minger_H`, `GBK_H`, `GVH_H`, `GVH`, `GV` (`NNNN*`) and `HNNNN_*` | Keep `domain`, `integration_type`, the matcher set (a removed matcher stops discovery for that SKU), and the dependencies (`http`/`websocket_api` back the panel and WS API; `frontend` is imported but not declared). `iot_class` and `version` are free (version goes through semantic-release). | Test that each `MODEL_PROFILES` SKU has all 8 matchers and that `model_from_ble_name` resolves a sample name for each. |

---

## 8. Riskiest points (summary)

1. **Entity unique_ids.** These include the switch suffix swap (`local_sound_playback`→`_local_sound_enabled`, `local_sound_enabled`→`_local_sound_mode`), number ids derived from translation keys, `_configured_strings` for the `configured_bulbs` select, and the lower-case colonless address. Any drift creates `_2` entities and breaks automations.
2. **Effect names.** The `effect_list` labels and aliases come from catalogue JSON plus collision and prefix rules, legacy scene and music aliases, and reserved names. Automations depend on exact strings.
3. **Storage version matrix.** Seven effect stores across 1.x/2.x, the migration-backup rollback, `EFFECT_SCHEMA_VERSION=2`, UUID and entry-id keying, and DreamView claims. Writing a newer version also blocks rollback to `rc.77`.
4. **DreamView claims.** Dropped (§5): members `rc.77` disabled stay disabled, and nothing touches private `hass.config_entries._store`.
5. **Config-entry semantics.** `VERSION=8`, the legacy option precedence (`effect_families`), model inference from the title, H6102 identity keys, and the advertised-model auto-migration that also rewrites registries.
6. **Restore-state.** The attribute and extra-data shapes must still restore brightness, colour and segments on the first boot after upgrade.
7. **Panel path and deep-link** `ha-govee-led-ble/editor/<entry_id>` (bookmarks and device page link), plus the legacy-suffix cleanup deny-list.
