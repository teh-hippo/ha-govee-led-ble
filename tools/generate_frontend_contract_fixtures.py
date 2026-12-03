"""Generate canonical backend payloads for frontend contract tests."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from custom_components.ha_govee_led_ble.const import MODEL_PROFILES, ModelProfile, device_profile
from custom_components.ha_govee_led_ble.effect_application import effect_compatibility_payload
from custom_components.ha_govee_led_ble.effect_catalogue import (
    MODEL_EFFECT_CATALOGUES,
    WORKSHOP_PROTOCOL_FIXTURES,
    custom_effect_catalogue_payload,
)
from custom_components.ha_govee_led_ble.effect_deployments import (
    DeploymentPhase,
    DeploymentRecord,
    ObservationConfidence,
)
from custom_components.ha_govee_led_ble.effect_domain import (
    EffectPair,
    LibraryItem,
    MultiEffect,
    MusicProfile,
    OpaqueContent,
    PaintedEffect,
    PaletteDiyEffect,
    RelativeBrightness,
    RetainedSceneEffect,
    SingleEffect,
    StaticRgbComposition,
    TargetHint,
    TypedMixedDiyEffect,
    TypedSingleDiyEffect,
    VideoProfile,
    effect_content_from_dict,
    effect_content_to_dict,
)
from custom_components.ha_govee_led_ble.effect_identity import ActiveEffectHint, ObservedDeviceState
from custom_components.ha_govee_led_ble.effect_preview import (
    PreviewHealthPhase,
    PreviewHealthStatus,
    PreviewPhase,
    PreviewStatus,
    PreviewWriteDisposition,
)
from custom_components.ha_govee_led_ble.effect_scenes import scene_catalogue_payload, scene_detail_payload
from custom_components.ha_govee_led_ble.effect_storage import LibrarySnapshot
from custom_components.ha_govee_led_ble.effect_websocket_payloads import (
    device_catalogue_settings,
    library_snapshot_payload,
)
from custom_components.ha_govee_led_ble.layered_scene_decoder import decode_workshop_effect
from custom_components.ha_govee_led_ble.scenes import SCENE_ENTRIES
from custom_components.ha_govee_led_ble.studio.contracts import (
    EFFECT_COMPILER_VERSION,
    EditorApiInfo,
    device_effect_capabilities,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = REPO_ROOT / "frontend" / "tests" / "fixtures" / "backend-contracts.json"
MODELS = tuple(MODEL_EFFECT_CATALOGUES)
TIMESTAMP = "2026-08-17T00:00:00Z"
ITEM_ID = UUID("00000000-0000-4000-8000-000000000001")
DEPLOYMENT_ID = UUID("00000000-0000-4000-8000-000000000003")
CONTENT_FAMILIES = {
    "static_rgb",
    "h617a_painted",
    "h617a_single",
    "h617a_multi",
    "h6179_single_diy",
    "h6179_mixed_diy",
    "palette_diy",
    "music_profile",
    "video_profile",
    "advanced",
    "workshop",
    "workshop_rgb",
    "workshop_rgbic_v2",
    "shared_scene_rgb",
    "shared_scene_rgbic_v1",
    "scene_builtin",
    "scene_palette",
    "scene_layered",
    "native_effect",
    "future_wave",
}


def _device_payload(model: str, profile: ModelProfile, config_entry_id: str) -> dict[str, Any]:
    device = device_effect_capabilities(
        config_entry_id,
        model,
        profile.name,
        profile.segment_count,
        light_entity_id="light.h617a_main" if model == "H617A" else None,
        physical_ic_count=profile.physical_ic_count,
        physical_ic_capacity=profile.physical_ic_capacity,
        profile=profile,
    ).to_dict()
    device.update(
        can_read=True,
        can_control=True,
        show_experimental_feedback=True,
        hw_version="1.00.01" if model == "H617A" else None,
        fw_version="1.02.03" if model == "H617A" else None,
        subordinate_20_version=None,
        subordinate_21_version=None,
    )
    device.update(device_catalogue_settings(model, profile=profile))
    device["active_state"] = None
    device["preview_health"] = PreviewHealthStatus(
        config_entry_id=config_entry_id,
        revision=1,
        phase=PreviewHealthPhase.HEALTHY,
        incident_id=None,
        error_code=None,
        error_message=None,
        write_disposition=PreviewWriteDisposition.COMPLETED,
        checked_at=TIMESTAMP,
    ).to_dict()
    return device


def _painted_segments() -> tuple[tuple[int, int, int] | None, ...]:
    return ((255, 0, 0),) * 3 + (None,) * 12


def _compact_scene_catalogue(model: str) -> dict[str, Any]:
    catalogue = cast(dict[str, Any], scene_catalogue_payload(model))
    scenes = cast(list[dict[str, Any]], catalogue["scenes"])
    selected: list[dict[str, Any]] = []
    parameter_kinds: set[str] = set()
    for scene in scenes:
        parameter_kind = cast(str, scene["parameter_kind"])
        if parameter_kind not in parameter_kinds:
            selected.append(scene)
            parameter_kinds.add(parameter_kind)
    category_ids = {scene["category_id"] for scene in selected}
    return {
        **catalogue,
        "categories": [
            category
            for category in cast(list[dict[str, Any]], catalogue["categories"])
            if category["id"] in category_ids
        ],
        "scenes": selected,
    }


def _representative_scene_details() -> dict[str, dict[str, Any]]:
    details: dict[str, dict[str, Any]] = {}
    for model in MODELS:
        for entry in SCENE_ENTRIES.get(model, ()):
            detail = cast(dict[str, Any], scene_detail_payload(model, entry.scene_id, entry.effect_id))
            kind = cast(dict[str, Any], detail["content"])["kind"]
            if isinstance(kind, str):
                details.setdefault(kind, detail)
            if {"scene_builtin", "scene_palette", "scene_layered", "native_effect"} <= details.keys():
                return details
    raise RuntimeError("Native scene catalogues do not cover every frontend scene-content family")


def _content_samples(
    catalogue: dict[str, Any],
    scene_details: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    workshop = WORKSHOP_PROTOCOL_FIXTURES[0].content("H617A")
    assert workshop.effect is not None
    workshop_payload = effect_content_to_dict(workshop)
    v2_source = bytes.fromhex("0a011e000100010001ffff0080010100800101ff00000000800000800000010000")
    v2_effect, v2_padding = decode_workshop_effect("H6053", v2_source, carrier="rgbic_v2")

    samples = {
        "static_rgb": effect_content_to_dict(
            StaticRgbComposition(((10, 20, 30),) * MODEL_PROFILES["H617A"].segment_count)
        ),
        "h617a_painted": effect_content_to_dict(
            PaintedEffect(
                "clockwise",
                50,
                80,
                _painted_segments(),
            )
        ),
        "h617a_single": effect_content_to_dict(SingleEffect(3, 3, 50, ((255, 0, 0), (0, 0, 255)))),
        "h617a_multi": effect_content_to_dict(
            MultiEffect(
                (EffectPair(0, 0), EffectPair(3, 3)),
                60,
                ((255, 0, 0), (0, 255, 0)),
            )
        ),
        "h6179_single_diy": effect_content_to_dict(TypedSingleDiyEffect("H6179", 0, 0, 50, ((255, 0, 0),))),
        "h6179_mixed_diy": effect_content_to_dict(
            TypedMixedDiyEffect(
                "H6179",
                (EffectPair(0, 0), EffectPair(2, 0)),
                50,
                ((255, 0, 0), (0, 0, 255)),
            )
        ),
        "palette_diy": effect_content_to_dict(PaletteDiyEffect("H6199", 2, 1, 70, ((255, 128, 0),))),
        "music_profile": effect_content_to_dict(
            MusicProfile("H617A", "separation", 50, (1, 2, 3), False, {"point": 3, "gradient": True})
        ),
        "video_profile": effect_content_to_dict(
            VideoProfile(
                "H6199",
                "movie",
                True,
                75,
                False,
                50,
                10,
                RelativeBrightness(100, 90, 80, 70),
                False,
            )
        ),
        "advanced": effect_content_to_dict(workshop.effect),
        "workshop": workshop_payload,
        "workshop_rgb": effect_content_to_dict(
            RetainedSceneEffect("H6053", "retained-rgb", None, bytes.fromhex("9301ffff800100ff0000"), carrier="rgb")
        ),
        "workshop_rgbic_v2": effect_content_to_dict(
            RetainedSceneEffect("H6053", "retained-v2", v2_effect, v2_source, v2_padding, "rgbic_v2")
        ),
        "shared_scene_rgb": effect_content_to_dict(
            RetainedSceneEffect(
                "H6053",
                "shared-rgb",
                None,
                bytes.fromhex("9301ffff800100ff0000"),
                carrier="rgb",
                application="shared_scene",
            )
        ),
        "shared_scene_rgbic_v1": effect_content_to_dict(
            RetainedSceneEffect(
                "H6053",
                "shared-v1",
                workshop.effect,
                workshop.raw_param,
                workshop.trailing_padding,
                application="shared_scene",
            )
        ),
        "scene_builtin": cast(dict[str, Any], scene_details["scene_builtin"]["content"]),
        "scene_palette": cast(dict[str, Any], scene_details["scene_palette"]["content"]),
        "scene_layered": cast(dict[str, Any], scene_details["scene_layered"]["content"]),
        "native_effect": cast(dict[str, Any], scene_details["native_effect"]["content"]),
        "future_wave": effect_content_to_dict(
            OpaqueContent(
                "future_wave",
                {
                    "schema": 7,
                    "enabled": False,
                    "nested": {"mode": "prism", "values": [1, None, "three"]},
                },
            )
        ),
    }
    if samples.keys() != CONTENT_FAMILIES:
        raise RuntimeError("Frontend content fixture coverage is incomplete")
    return samples


def rendered_data() -> str:
    catalogue = cast(dict[str, Any], custom_effect_catalogue_payload())
    scene_details = _representative_scene_details()
    item = LibraryItem(
        id=ITEM_ID,
        version=1,
        updated_at=TIMESTAMP,
        name="Canonical painted effect",
        content=PaintedEffect("clockwise", 50, 80, _painted_segments()),
        target_hint=TargetHint("H617A", MODEL_PROFILES["H617A"].segment_count),
    )
    scene_item = LibraryItem(
        id=UUID("00000000-0000-4000-8000-000000000004"),
        version=1,
        updated_at=TIMESTAMP,
        name="Canonical palette scene",
        content=effect_content_from_dict(scene_details["scene_palette"]["content"]),
    )
    h6179_diy_item = LibraryItem(
        id=UUID("00000000-0000-4000-8000-000000000005"),
        version=1,
        updated_at=TIMESTAMP,
        name="Canonical H6179 DIY",
        content=TypedSingleDiyEffect("H6179", 0, 0, 50, ((255, 0, 0),)),
    )
    h6179_music_item = LibraryItem(
        id=UUID("00000000-0000-4000-8000-000000000006"),
        version=1,
        updated_at=TIMESTAMP,
        name="Canonical H6179 music",
        content=MusicProfile("H6179", "mode_0", 50),
    )
    deployment = DeploymentRecord(
        operation_id=DEPLOYMENT_ID,
        config_entry_id="h617a-main",
        diy_code=800,
        phase=DeploymentPhase.CONFIRMED,
        compiler_version=EFFECT_COMPILER_VERSION,
        artifact_sha256=sha256(b"frontend-contract-fixture").hexdigest(),
        updated_at=TIMESTAMP,
        content_kind="h617a_painted",
        source_kind="saved_effect",
        selector_label=item.name,
        source_origin_kind=item.origin.kind.value,
        source_origin_id=item.origin.source_id,
        source_content_hash=item.content_hash,
        item_id=ITEM_ID,
        item_version=1,
        progress_current=2,
        progress_total=2,
        verification_confidence=ObservationConfidence.ACTIVATION_MATCH,
    )
    preview = PreviewStatus(
        session_id="fixture-session",
        config_entry_id="h617a-main",
        revision=1,
        sequence=4,
        phase=PreviewPhase.CONFIRMED,
        content_kind="h617a_painted",
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        error_code=None,
    )
    active_state = ObservedDeviceState(
        config_entry_id="h617a-main",
        mode="custom",
        observed_at=TIMESTAMP,
        confidence=ObservationConfidence.ACTIVATION_MATCH,
        diy_code=800,
        matched_operation_id=DEPLOYMENT_ID,
        active_effect=ActiveEffectHint.from_record(
            deployment,
            observable_signature="custom:800",
            confidence=ObservationConfidence.ACTIVATION_MATCH,
        ),
    )
    library_snapshot = LibrarySnapshot((item, scene_item, h6179_diy_item, h6179_music_item))
    devices = []
    for model in MODELS:
        device = _device_payload(model, MODEL_PROFILES[model], f"{model.lower()}-main")
        device["active_state"] = active_state.to_public_dict() if model == "H617A" else None
        device["effect_compatibilities"] = {
            str(saved.id): effect_compatibility_payload(saved, model, MODEL_PROFILES[model])
            for saved in library_snapshot.items
        }
        device["compatibility_revision"] = "0:0"
        devices.append(device)
    document = {
        "schema_version": 1,
        "responses": {
            "editor_info": EditorApiInfo(integration_version="0.0.0-test").to_dict(),
            "devices": devices,
            "custom_catalogue": catalogue,
            "library_snapshot": library_snapshot_payload(library_snapshot),
            "library_item": item.to_dict(),
            "preview_status": preview.to_dict(),
            "scene_catalogues": {model: _compact_scene_catalogue(model) for model in MODELS if model in SCENE_ENTRIES},
            "scene_details": scene_details,
        },
        "content_samples": _content_samples(catalogue, scene_details),
        "device_profile_samples": {
            name: _device_payload("H6125", profile, f"h6125-{name}")
            for name, profile in (
                ("original", device_profile("H6125", 1, 1, firmware="1.00.11", hardware="1.00.01")),
                ("modern", device_profile("H6125", 10, 2, firmware="3.04.37", hardware="3.01.10")),
            )
        },
    }
    return f"{json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True)}\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = rendered_data()
    if args.check:
        if not OUTPUT_PATH.exists() or OUTPUT_PATH.read_text(encoding="utf-8") != rendered:
            print(f"{OUTPUT_PATH.relative_to(REPO_ROOT)} is out of date")
            return 1
        return 0
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
