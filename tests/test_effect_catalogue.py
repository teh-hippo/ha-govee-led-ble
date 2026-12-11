"""Model-aware Effect Studio catalogue contracts."""

import base64
from dataclasses import replace
from typing import Any, cast
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.ha_govee_led_ble import music_commands
from custom_components.ha_govee_led_ble.const import MODEL_PROFILES, MUSIC_MODE_SLUGS, device_profile
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.coordinator_expectations import expectations_from_packet
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode
from custom_components.ha_govee_led_ble.effect_catalogue import (
    EFFECT_STUDIO_CATALOGUE_SCHEMA_VERSION,
    H617A_CATALOGUE_TEMPLATES,
    H617A_NATIVE_MUSIC_MODES,
    H617A_PAINTED_EFFECTS,
    H617A_TYPE04_APPLY_CODE,
    H617A_TYPE04_FAMILIES,
    H6199_CATALOGUE_TEMPLATES,
    H6199_NATIVE_MUSIC_MODES,
    H6199_PALETTE_DIY_FAMILIES,
    H6199_VIDEO_MODES,
    H7020_DIY_FAMILIES,
    H7020_NATIVE_DIY_CONTRACTS,
    H7020_NATIVE_DIY_SEEDS,
    H7020_NATIVE_DIY_TEMPLATES,
    H7020_NATIVE_MUSIC_MODES,
    H7029_NATIVE_DIY_CONTRACTS,
    H7029_NATIVE_DIY_TEMPLATES,
    LEGACY_CATALOGUE_SKU,
    MODEL_EFFECT_CATALOGUES,
    WORKSHOP_PROTOCOL_FIXTURES,
    _single_template,
    custom_effect_catalogue_payload,
    requires_diy_destination_consent,
    resolve_catalogue_template,
    validate_catalogue_template_identity,
)
from custom_components.ha_govee_led_ble.effect_compiler import (
    CompiledEffect,
    compile_application,
    compile_effect,
    validate_compiled_geometry,
)
from custom_components.ha_govee_led_ble.effect_contracts import (
    RELEASE_CAPABILITY_CONTRACT,
    ApplicationRoute,
    CapabilityState,
    CapabilityWorkflow,
    CompilerDeployerStrategy,
    ContentProjection,
    FrontendVisibility,
    SelectorPolicy,
    VerificationConfidence,
    frontend_release_capabilities,
    release_capabilities_for_model,
    release_capability,
    release_content_reference_model,
    release_projection_capability,
    release_selector_policy,
    studio_apply_capability_state,
    workflow_capability_state,
)
from custom_components.ha_govee_led_ble.effect_domain import (
    BuiltinScene,
    EffectPair,
    JsonValue,
    LayeredEffect,
    LibraryItem,
    MultiEffect,
    MusicProfile,
    NativeEffect,
    PaintedEffect,
    PaletteDiyEffect,
    RetainedSceneEffect,
    SingleEffect,
    TargetHint,
    VideoProfile,
    effect_content_workflow,
)
from custom_components.ha_govee_led_ble.effect_runtime import async_prepare_application
from custom_components.ha_govee_led_ble.effect_websocket_payloads import item_summary
from custom_components.ha_govee_led_ble.generated_protocol.diy_type03 import DiyType03
from custom_components.ha_govee_led_ble.generated_protocol_adapter import build_h617a_scene
from custom_components.ha_govee_led_ble.layered_scene import CatalogueRef
from custom_components.ha_govee_led_ble.layered_scene_decoder import (
    decode_catalogue_layered_scene,
    decode_workshop_effect,
    encode_workshop_effect,
)
from custom_components.ha_govee_led_ble.palette_scene_decoder import decode_catalogue_palette_scene
from custom_components.ha_govee_led_ble.protocol_admission import require_profile_packet
from custom_components.ha_govee_led_ble.protocol_h6199 import build_h6199_scene
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES


def test_explicit_diy_destination_policy_is_limited_to_qualified_catalogues():
    expected = {
        "H605C",
        "H6046",
        "H6053",
        "H6181",
        "H6182",
        "H6179",
        "H6199",
        "H6072",
        "H7020",
        "H7029",
        "H7025",
        "H600A",
    }
    actual = {model for model in MODEL_EFFECT_CATALOGUES if requires_diy_destination_consent(model)}

    assert actual == expected
    assert not requires_diy_destination_consent("H617A")


def test_h7029_catalogue_owns_exact_native_templates_without_music_modes():
    catalogue = MODEL_EFFECT_CATALOGUES["H7029"]
    assert catalogue.music_modes == ()
    assert [contract.layer_count for contract in H7029_NATIVE_DIY_CONTRACTS] == [4, 4]
    assert [template.label for template in H7029_NATIVE_DIY_TEMPLATES] == ["Spin 1", "Spin 2"]
    contents = [cast(LayeredEffect, template.content) for template in H7029_NATIVE_DIY_TEMPLATES]
    assert [len(content.layers) for content in contents] == [4, 4]
    assert [layer.selected_movement.direction for layer in contents[0].layers] == [1, 3, 1, 3]
    assert [layer.selected_movement.direction for layer in contents[1].layers] == [3, 1, 3, 1]
    assert len(catalogue.templates) == 9


def test_revision_catalogue_projects_family_bounds_without_mutating_the_ceiling():
    catalogue = MODEL_EFFECT_CATALOGUES["H6127"]
    ceiling = catalogue.to_dict()
    for firmware, palette_max, music_variants, mixed in (
        ("1.01.16", 4, {6, 7}, False),
        ("1.01.20", 8, {6, 7, 8}, True),
    ):
        profile = device_profile("H6127", 1, 1, firmware=firmware, hardware="1.00.01")
        payload = catalogue.to_dict(profile=profile)
        assert payload["limits"]["palette_max"] == palette_max
        assert {family["family"] for family in payload["effects"]} == {0, 1, 2, 3, 4}
        music = next(family for family in payload["effects"] if family["family"] == 4)
        assert {variation["variant"] for variation in music["variations"]} == music_variants
        assert payload["supports"]["multi"] == ("supported" if mixed else "unsupported")
        assert payload["painted_effects"] == []
        assert payload["music_settings"]["spectrum"]["colour_default"] == [255, 0, 0]
        spectrum = next(
            template["content"] for template in payload["templates"] if template["id"] == "template:music:spectrum"
        )
        assert spectrum["colour"] == [255, 0, 0]
        assert all(template["content"].get("family", 0) in {0, 1, 2, 3, 4} for template in payload["templates"])
        for template in payload["templates"]:
            resolved = resolve_catalogue_template("H6127", template["id"], profile=profile)
            assert resolved.to_dict() == template
            validate_catalogue_template_identity("H6127", resolved.id, resolved.content, profile=profile)
            assert compile_application(
                LibraryItem.new(resolved.label, resolved.content), "H6127", profile=profile
            ).packets
        if palette_max == 4:
            assert any(template["id"] == "template:single:4:6" for template in payload["templates"])
            with pytest.raises(ValueError, match="does not support"):
                resolve_catalogue_template("H6127", "template:single:4:8", profile=profile)
    assert catalogue.to_dict() == ceiling


def test_h61e5_exact_catalogue_and_release_routes_admit_complete_scope():
    profile = MODEL_PROFILES["H61E5"]
    catalogue = MODEL_EFFECT_CATALOGUES["H61E5"]
    workflows = {capability.workflow for capability in release_capabilities_for_model("H61E5")}

    assert not catalogue.advanced_create
    assert workflows == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.PAINTED,
        CapabilityWorkflow.SINGLE,
        CapabilityWorkflow.MULTI,
        CapabilityWorkflow.NATIVE_MUSIC,
        CapabilityWorkflow.ADVANCED,
    }
    assert tuple(family.family for family in catalogue.effects) == (0, 1, 2, 3, 8, 9, 10, 4)
    native_templates = {
        template.content.native_diy for template in catalogue.templates if isinstance(template.content, LayeredEffect)
    }
    assert native_templates == {
        501,
        502,
        503,
        504,
        505,
        506,
        507,
    }

    scene = MODEL_SCENES["H61E5"]["rainbow"]
    compile_application(
        LibraryItem.new(scene.name, BuiltinScene(CatalogueRef("H61E5", scene.scene_id, scene.effect_id))),
        "H61E5",
        profile=profile,
    )
    compile_application(
        LibraryItem.new("Paint", resolve_catalogue_template("H61E5", "template:paint").content),
        "H61E5",
        diy_code=321,
        profile=profile,
    )
    for family in catalogue.effects:
        compile_application(
            LibraryItem.new(
                family.label,
                SingleEffect(family.family, family.variations[0].variant, 50, ((255, 0, 0),) * 2),
            ),
            "H61E5",
            diy_code=321,
            profile=profile,
        )
    compile_application(
        LibraryItem.new(
            "Mixed",
            MultiEffect(
                (EffectPair(0, 0), EffectPair(1, 0)),
                50,
                ((255, 0, 0), (0, 255, 0)),
            ),
        ),
        "H61E5",
        diy_code=321,
        profile=profile,
    )
    for selector in (501, 502, 503, 504, 505, 506, 507):
        template = resolve_catalogue_template("H61E5", f"template:native-diy:{selector}")
        compile_application(LibraryItem.new(template.label, template.content), "H61E5", profile=profile)


def test_h612a_exact_catalogue_and_release_routes_compile_scene_application():
    profile = device_profile("H612A", 1, 2)
    workflows = {capability.workflow for capability in release_capabilities_for_model("H612A")}

    assert workflows == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.EDITED_PALETTE_SCENES,
        CapabilityWorkflow.LAYERED_SCENES,
        CapabilityWorkflow.PAINTED,
        CapabilityWorkflow.SINGLE,
        CapabilityWorkflow.MULTI,
        CapabilityWorkflow.NATIVE_MUSIC,
        CapabilityWorkflow.ADVANCED,
        CapabilityWorkflow.WORKSHOP,
    }
    scene = MODEL_SCENES["H612A"]["sunrise"]
    compiled = compile_application(
        LibraryItem.new(scene.name, BuiltinScene(CatalogueRef("H612A", scene.scene_id, scene.effect_id))),
        "H612A",
        profile=profile,
    )
    assert compiled.packets


def test_h8604_exact_catalogue_and_release_routes_compile_declared_applications():
    profile = device_profile("H8604", 1, 1)
    workflows = {capability.workflow for capability in release_capabilities_for_model("H8604")}

    assert workflows == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.EDITED_PALETTE_SCENES,
        CapabilityWorkflow.LAYERED_SCENES,
        CapabilityWorkflow.PAINTED,
        CapabilityWorkflow.SINGLE,
        CapabilityWorkflow.MULTI,
        CapabilityWorkflow.NATIVE_MUSIC,
        CapabilityWorkflow.VIDEO,
        CapabilityWorkflow.ADVANCED,
        CapabilityWorkflow.WORKSHOP,
    }
    catalogue = MODEL_EFFECT_CATALOGUES["H8604"]
    assert profile.physical_ic_count is not None
    for template in catalogue.templates:
        content = template.content
        if isinstance(content, PaintedEffect):
            content = replace(content, segments=(None,) * profile.physical_ic_count)
        compiled = compile_application(
            LibraryItem.new(template.label, content),
            "H8604",
            diy_code=254,
            profile=profile,
        )
        assert compiled
    scene = MODEL_SCENES["H8604"]["sunrise"]
    compiled = compile_application(
        LibraryItem.new(scene.name, BuiltinScene(CatalogueRef("H8604", scene.scene_id, scene.effect_id))),
        "H8604",
        profile=profile,
    )
    assert compiled.packets


def test_h8604_admitted_workflows_compile_across_known_pacts_and_reject_unknown_pact() -> None:
    scenes = {
        scene_type: next(scene for scene in MODEL_SCENES["H8604"].values() if scene.scene_type == scene_type)
        for scene_type in (0, 1, 2)
    }
    palette_scene = decode_catalogue_palette_scene("H8604", scenes[1])
    layered_scene = decode_catalogue_layered_scene("H8604", scenes[2])
    assert palette_scene is not None and layered_scene is not None
    raw_layered = base64.b64decode(scenes[2].param, validate=True)
    workshop_effect, trailing_padding = decode_workshop_effect("H8604", raw_layered)
    assert workshop_effect is not None
    catalogue = MODEL_EFFECT_CATALOGUES["H8604"]

    workflow_content = (
        BuiltinScene(
            CatalogueRef("H8604", scenes[0].scene_id, scenes[0].effect_id),
        ),
        palette_scene,
        layered_scene,
        resolve_catalogue_template("H8604", "template:paint").content,
        SingleEffect(0, 0, 50, ((1, 2, 3), (4, 5, 6))),
        MultiEffect(
            (EffectPair(0, 0), EffectPair(1, 0)),
            50,
            ((1, 2, 3), (4, 5, 6)),
        ),
        MusicProfile("H8604", "energetic", 42),
        next(template.content for template in catalogue.templates if isinstance(template.content, VideoProfile)),
        layered_scene.effect,
        RetainedSceneEffect(
            "H8604",
            "candidate",
            workshop_effect,
            raw_param=raw_layered,
            trailing_padding=trailing_padding,
        ),
    )
    expected_workflows = {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.EDITED_PALETTE_SCENES,
        CapabilityWorkflow.LAYERED_SCENES,
        CapabilityWorkflow.PAINTED,
        CapabilityWorkflow.SINGLE,
        CapabilityWorkflow.MULTI,
        CapabilityWorkflow.NATIVE_MUSIC,
        CapabilityWorkflow.VIDEO,
        CapabilityWorkflow.ADVANCED,
        CapabilityWorkflow.WORKSHOP,
    }
    assert {
        CapabilityWorkflow(effect_content_workflow(content) or "") for content in workflow_content
    } == expected_workflows

    for pact in ((1, 1), (2, 1), (3, 1)):
        profile = device_profile("H8604", *pact)
        for content in workflow_content:
            item = LibraryItem.new(f"H8604 {effect_content_workflow(content)}", content)
            compiled = compile_application(item, "H8604", profile=profile)
            validate_compiled_geometry(compiled, profile)
            if not isinstance(content, MusicProfile | VideoProfile):
                assert compile_effect(item, "H8604", profile=profile).packets

        for scene_type in (0, 1, 2):
            scene = scenes[scene_type]
            compiled = compile_application(
                LibraryItem.new(
                    f"H8604 type {scene_type}",
                    BuiltinScene(CatalogueRef("H8604", scene.scene_id, scene.effect_id)),
                ),
                "H8604",
                profile=profile,
            )
            assert isinstance(compiled, CompiledEffect)
            assert compiled.workflow is CapabilityWorkflow.NATIVE_SCENES
            validate_compiled_geometry(compiled, profile)

    unknown = device_profile("H8604", 4, 1)
    for content in workflow_content:
        with pytest.raises(ValueError, match="not support|supports no effects"):
            compile_application(
                LibraryItem.new(f"H8604 unknown {effect_content_workflow(content)}", content),
                "H8604",
                profile=unknown,
            )


@pytest.mark.asyncio
@pytest.mark.parametrize("pact", [(1, 1), (2, 1), (3, 1)])
@pytest.mark.parametrize(
    "content",
    [
        PaintedEffect(
            "clockwise",
            50,
            100,
            ((255, 0, 0),) * 90,
            addressing="physical_ic",
            background=(255, 255, 255),
        ),
        SingleEffect(0, 0, 50, ((1, 2, 3),)),
        MultiEffect((EffectPair(0, 0), EffectPair(1, 0)), 50, ((1, 2, 3),)),
    ],
)
async def test_h8604_preparation_rejects_non_fixed_diy_selector_before_coordinator_write(
    hass,
    monkeypatch: pytest.MonkeyPatch,
    pact,
    content,
) -> None:
    coordinator = GoveeBLECoordinator(hass, "AA:BB:CC:DD:EE:FF", "H8604", configuration_url=None)
    coordinator.pact_type, coordinator.pact_code = pact
    coordinator._resolve_device_profile()
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_runtime.async_prepare_effect_profile",
        AsyncMock(return_value=coordinator.profile),
    )
    item = LibraryItem.new("Fixed H8604 DIY", content)

    prepared = await async_prepare_application(coordinator, item)
    assert isinstance(prepared, CompiledEffect)
    assert prepared.diy_code == 254
    with pytest.raises(ValueError, match="temporary selector 254"):
        await async_prepare_application(coordinator, item, diy_code=255)


def test_h61f5_exact_native_presets_are_bounded_and_revision_independent() -> None:
    selectors = (501, 502, 504, 505, 506)
    catalogue = MODEL_EFFECT_CATALOGUES["H61F5"]
    payload = catalogue.to_dict()
    workflows = {capability.workflow for capability in release_capabilities_for_model("H61F5")}

    assert not catalogue.advanced_create
    assert payload["advanced_create"] is False
    supports = cast(dict[str, str], payload["supports"])
    assert supports["advanced"] == "supported"
    assert supports["workshop"] == "unsupported"
    assert CapabilityWorkflow.ADVANCED in workflows
    assert CapabilityWorkflow.WORKSHOP not in workflows
    assert MODEL_PROFILES["H61F5"].supports_advanced_effects is False
    advanced = release_capability("H61F5", CapabilityWorkflow.ADVANCED)
    assert advanced is not None
    assert advanced.label == "Native presets"
    assert advanced.verification_confidence is VerificationConfidence.SELECTION_ONLY
    assert (
        tuple(
            template.content.native_diy
            for template in catalogue.templates
            if isinstance(template.content, LayeredEffect)
        )
        == selectors
    )

    profiles = (
        MODEL_PROFILES["H61F5"],
        device_profile("H61F5", 4, 1),
        device_profile("H61F5", 3, 1),
    )
    assert profiles[0].color_temp_range == profiles[2].color_temp_range == (2700, 6500)
    assert profiles[1].color_temp_range == (1000, 10000)

    revision_bodies: list[tuple[tuple[bytes, ...], ...]] = []
    for profile in profiles:
        compiled_bodies: list[tuple[bytes, ...]] = []
        for selector in selectors:
            template = resolve_catalogue_template("H61F5", f"template:native-diy:{selector}", profile=profile)
            assert isinstance(template.content, LayeredEffect)
            compiled = compile_application(LibraryItem.new(template.label, template.content), "H61F5", profile=profile)
            assert isinstance(compiled, CompiledEffect)
            validate_compiled_geometry(compiled, profile)
            for packet in compiled.packets:
                require_profile_packet(packet, profile)
            assert compiled.physical_ic_count == 50
            assert compiled.body_template_id == selector
            compiled_bodies.append(compiled.upload_packets)
        assert len(set(compiled_bodies)) == len(selectors)
        revision_bodies.append(tuple(compiled_bodies))
    assert revision_bodies[0] == revision_bodies[1] == revision_bodies[2]

    geometry = {
        selector: resolve_catalogue_template("H61F5", f"template:native-diy:{selector}").content
        for selector in selectors
    }
    meteor = geometry[504]
    bloom = geometry[506]
    assert isinstance(meteor, LayeredEffect)
    assert isinstance(bloom, LayeredEffect)
    assert tuple((layer.selection.param_1, layer.selection.param_2) for layer in meteor.layers) == (
        (0, 10),
        (0, 10),
        (0, 10),
    )
    assert tuple((layer.selection.param_1, layer.selection.param_2) for layer in bloom.layers[2:]) == (
        (0, 25),
        (0, 25),
    )
    assert MODEL_PROFILES["H61F5"].segment_count_ic_divisor == 5
    assert MODEL_PROFILES["H61F5"].segment_count == 10
    with pytest.raises(ValueError, match="layered-scene framing is not supported"):
        compile_application(
            LibraryItem.new("Unrestricted Advanced", replace(meteor, native_diy=None)),
            "H61F5",
        )


def test_native_summaries_classify_every_model_and_scene():
    from custom_components.ha_govee_led_ble.effect_scenes import _scene_content
    from custom_components.ha_govee_led_ble.layered_scene import CatalogueRef

    for catalogue in MODEL_EFFECT_CATALOGUES.values():
        for template in catalogue.templates:
            if isinstance(template.content, NativeEffect):
                item = LibraryItem.new(template.label, template.content)
                summary = item_summary(item)
                assert summary["native_workflow"] == item.content.workflow
                assert summary["model"] == item.content.model
    for model in ("H1771", "H60A6", "H6093"):
        scene = next(entry for entry in MODEL_SCENES[model].values() if entry.scene_type == 5 and entry.param)
        content = _scene_content(scene, CatalogueRef(model, scene.scene_id, scene.effect_id), None, None)
        summary = item_summary(LibraryItem.new("Scene", content))
        assert summary["native_workflow"] == "layered_scenes"
        assert summary["template"] == {
            "sku": model,
            "scene_id": scene.scene_id,
            "effect_id": scene.effect_id,
            "catalogue_schema_version": 1,
        }


@pytest.mark.parametrize(
    "content",
    (
        SingleEffect(family=5, variant=0, speed=1, palette=((10, 20, 30),)),
        MultiEffect(
            effects=tuple(EffectPair(family, 0) for family in (0, 5, 11, 13)),
            speed=100,
            palette=((10, 20, 30), (40, 50, 60)),
        ),
    ),
)
def test_h6046_diy_uses_approved_slot_and_own_envelope(content):
    from custom_components.ha_govee_led_ble.effect_compiler import compile_effect
    from custom_components.ha_govee_led_ble.effect_protocol_decoder import decode_effect_frames
    from custom_components.ha_govee_led_ble.generated_protocol_adapter import require_profile_packet

    item = LibraryItem.new("H6046 DIY", content)
    with pytest.raises(ValueError, match="approved|DIY code"):
        compile_effect(item, "H6046")
    compiled = compile_effect(item, "H6046", diy_code=4096)
    for packet in (*compiled.upload_packets, compiled.activation_packet):
        require_profile_packet(packet, MODEL_PROFILES["H6046"])
    assert decode_effect_frames(compiled.upload_packets, "H6046", compiled.upload_transport) == content
    assert compiled.activation_packet[2:5] == b"\x0a\x00\x10"


def test_h6046_workshop_uses_selector_not_catalogue_identity():
    from custom_components.ha_govee_led_ble.effect_compiler import compile_effect
    from custom_components.ha_govee_led_ble.effect_protocol_decoder import decode_effect_frames
    from custom_components.ha_govee_led_ble.layered_scene import CatalogueRef
    from custom_components.ha_govee_led_ble.layered_scene_decoder import decode_layered_scene

    entry = next(scene for scene in MODEL_SCENES["H6046"].values() if scene.scene_type == 2)
    content = decode_layered_scene(
        CatalogueRef("H6046", entry.scene_id, entry.effect_id), base64.b64decode(entry.param)
    ).effect
    compiled = compile_effect(LibraryItem.new("H6046 Workshop", content), "H6046")
    assert compiled.activation_packet[2:5] == b"\x04\x91\x01"
    assert decode_effect_frames(compiled.upload_packets, "H6046", compiled.upload_transport) == content


@pytest.mark.parametrize("template_id", [17, 18])
def test_native_template_identity_does_not_replace_its_activation_selector(template_id):
    from custom_components.ha_govee_led_ble.effect_compiler import compile_application, validate_compiled_geometry

    profile = MODEL_PROFILES["H705A"]
    content = resolve_catalogue_template("H705A", f"template:native-diy:{template_id}", profile=profile).content
    assert isinstance(content, LayeredEffect)
    compiled = compile_application(LibraryItem.new("Spin", content), "H705A", profile=profile)
    assert compiled.activation_packet == bytes.fromhex("330504fc01").ljust(19, b"\0") + b"\xcf"
    assert compiled.body_template_id == template_id and compiled.selector_kind == "scene"
    validate_compiled_geometry(compiled, profile)
    generic = compile_application(
        LibraryItem.new("Advanced", replace(content, native_diy=None)), "H705A", profile=profile
    )
    assert generic.activation_packet == bytes.fromhex("3305049201").ljust(19, b"\0") + b"\xa1"
    validate_compiled_geometry(generic, profile)


def test_h1a43_catalogue_exposes_native_music_without_unqualified_diy() -> None:
    catalogue = MODEL_EFFECT_CATALOGUES["H1A43"]
    assert not (catalogue.painted_effects or catalogue.effects or catalogue.workshop_templates)
    assert {effect_content_workflow(template.content) for template in catalogue.templates} == {
        CapabilityWorkflow.NATIVE_MUSIC
    }
    assert {capability.workflow for capability in release_capabilities_for_model("H1A43")} == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.NATIVE_MUSIC,
    }


def test_model_aware_catalogue_includes_supported_models_and_legacy_h617a_view() -> None:
    catalogue = custom_effect_catalogue_payload()

    assert catalogue["schema_version"] == EFFECT_STUDIO_CATALOGUE_SCHEMA_VERSION
    assert catalogue["sku"] == LEGACY_CATALOGUE_SKU
    assert set(catalogue["models"]) == {
        "H1771",
        "H6022",
        "H600A",
        "H6046",
        "H6053",
        "H1A42",
        "H1A43",
        "H1AB2",
        "H605C",
        "H601C",
        "H6072",
        "H6076",
        "H607C",
        "H6093",
        "H6097",
        "H6099",
        "H60A1",
        "H60A6",
        "H60B0",
        "H60B2",
        "H6102",
        "H6117",
        "H612A",
        "H6125",
        "H6127",
        "H6138",
        "H6139",
        "H6159",
        "H6179",
        "H6181",
        "H6182",
        "H618A",
        "H617A",
        "H617C",
        "H617E",
        "H617F",
        "H619A",
        "H6199",
        "H61E5",
        "H61F5",
        "H66A0",
        "H8604",
        "H7020",
        "H7029",
        "H7025",
        "H705A",
        "H70C2",
    }
    assert catalogue["models"] == {sku: model.to_dict() for sku, model in MODEL_EFFECT_CATALOGUES.items()}
    assert catalogue["painted_effects"] == list(H617A_PAINTED_EFFECTS)
    assert catalogue["effects"] == [family.to_dict() for family in H617A_TYPE04_FAMILIES]
    assert catalogue["music_modes"] == [mode.to_dict() for mode in H617A_NATIVE_MUSIC_MODES]
    assert catalogue["video_modes"] == []
    assert catalogue["templates"] == [template.to_dict() for template in H617A_CATALOGUE_TEMPLATES]
    assert catalogue["limits"] == {
        "palette_min": 1,
        "palette_max": 8,
        "multi_max": 4,
        "speed_min": 0,
        "speed_max": 100,
        "brightness_min": 0,
        "brightness_max": 100,
        "music_sensitivity_min": 0,
        "music_sensitivity_max": 99,
    }
    assert H617A_TYPE04_APPLY_CODE == 24
    assert catalogue["apply"] == {
        "painted": "supported",
        "single": "supported",
        "multi": "supported",
        "palette_diy": "unsupported",
        "workshop": "supported",
    }


def test_h617e_has_exact_release_capability_records():
    h617a = release_capabilities_for_model("H617A")
    h617c = release_capabilities_for_model("H617C")
    h617e = release_capabilities_for_model("H617E")

    assert {capability.workflow for capability in h617c} == {capability.workflow for capability in h617a}
    assert all(
        capability.model == "H617C" and capability.verification_confidence is VerificationConfidence.SELECTION_ONLY
        for capability in h617c
    )
    assert {capability.workflow for capability in h617e} == {capability.workflow for capability in h617a}
    assert all(capability.model == "H617E" for capability in h617e)


def test_h617c_30_ic_music_and_diy_catalogue_contracts() -> None:
    from custom_components.ha_govee_led_ble.effect_catalogue import resolve_catalogue_template
    from custom_components.ha_govee_led_ble.effect_compiler import compile_application
    from custom_components.ha_govee_led_ble.music_commands import build_music_params
    from custom_components.ha_govee_led_ble.music_semantics import compile_music_parameters, music_params_for_mode
    from custom_components.ha_govee_led_ble.transport import reassemble_a3

    profile = MODEL_PROFILES["H617C"]
    expected = {
        0x30: "3007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a50",
        0x31: "3107ff0000ff7f00ffff0000ff000000ff00ffff8b00ff05640a",
        0x32: "3207ff0000ff7f00ffff0000ff000000ff00ffff8b00ff030063",
        0x33: "3307ff0000ff7f00ffff0000ff000000ff00ffff8b00ff01010119620103040c",
        0x34: "3407ff0000ff7f00ffff0000ff000000ff00ffff8b00ff000f0a0107",
        0x35: "3507ff0000ff7f00ffff0000ff000000ff00ffff8b00ff01020355",
        0x37: "3707ff0000ff7f00ffff0000ff000000ff00ffff8b00ff061400",
    }
    for mode_code, body in expected.items():
        defaults = {spec.profile_key: spec.default for spec in music_params_for_mode(mode_code, profile)}
        compiled = compile_music_parameters(defaults, mode_code, profile)
        companion = reassemble_a3(build_music_params(mode_code, compiled, profile=profile))
        assert companion[2] == 0x41 and companion[3:].startswith(bytes.fromhex(body))
    assert (music_params_for_mode(0x34, profile)[0].min_value, music_params_for_mode(0x34, profile)[0].max_value) == (
        9,
        18,
    )
    assert (music_params_for_mode(0x37, profile)[0].default, music_params_for_mode(0x37, profile)[0].max_value) == (
        6,
        6,
    )
    paint = resolve_catalogue_template("H617C", "template:paint", profile=profile).content
    assert isinstance(paint, PaintedEffect) and paint.addressing == "physical_ic" and len(paint.segments) == 30
    assert item_summary(LibraryItem.new("Paint", paint, target_hint=TargetHint("H617C")))["model"] == "H617C"
    assert "model" not in item_summary(LibraryItem.new("Paint", paint))
    meteor = resolve_catalogue_template("H617C", "template:native-diy:504", profile=profile).content
    bloom_diy = resolve_catalogue_template("H617C", "template:native-diy:506", profile=profile).content
    assert isinstance(meteor, LayeredEffect) and all(layer.selection.quantity == 6 for layer in meteor.layers)
    assert isinstance(bloom_diy, LayeredEffect) and [layer.selection.quantity for layer in bloom_diy.layers[2:]] == [
        15,
        15,
    ]
    studio = compile_application(LibraryItem.new("Studio", replace(meteor, native_diy=None)), "H617C", profile=profile)
    assert studio.diy_code == 402 and studio.selector_kind == "scene"


def test_h70c2_compiles_200_ic_physical_paint() -> None:
    from custom_components.ha_govee_led_ble.effect_catalogue import resolve_catalogue_template
    from custom_components.ha_govee_led_ble.effect_compiler import compile_application

    profile = MODEL_PROFILES["H70C2"]
    paint = resolve_catalogue_template("H70C2", "template:paint", profile=profile).content

    assert isinstance(paint, PaintedEffect)
    assert paint.addressing == "physical_ic" and len(paint.segments) == 200
    compiled = compile_application(LibraryItem.new("Paint", paint), "H70C2", diy_code=800, profile=profile)
    assert compiled.diy_code == 800
    assert compiled.upload_transport == "a3"
    assert compiled.physical_ic_count == 200
    capabilities = release_capabilities_for_model("H70C2")
    assert all(
        capability.verification_confidence is VerificationConfidence.SELECTION_ONLY for capability in capabilities
    )
    assert {capability.workflow for capability in capabilities} == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.EDITED_PALETTE_SCENES,
        CapabilityWorkflow.LAYERED_SCENES,
        CapabilityWorkflow.PAINTED,
        CapabilityWorkflow.SINGLE,
        CapabilityWorkflow.MULTI,
        CapabilityWorkflow.NATIVE_MUSIC,
        CapabilityWorkflow.ADVANCED,
    }


async def test_h617c_persisted_legacy_music_bodies_survive_upgrade() -> None:
    from uuid import uuid4

    from custom_components.ha_govee_led_ble.effect_deployments import (
        DeploymentPhase,
        DeploymentRecord,
        EffectDeploymentRepository,
        PriorControlState,
    )
    from custom_components.ha_govee_led_ble.music_commands import validate_music_body
    from custom_components.ha_govee_led_ble.music_semantics import H617A_MUSIC_VARIANTS
    from tests.storage_test_double import InMemoryVersionedDocumentStore

    profile = MODEL_PROFILES["H617C"]
    slugs = {value: key for key, value in MUSIC_MODE_SLUGS.items()}
    records = {}
    for variant in H617A_MUSIC_VARIANTS:
        if not variant.template:
            continue
        slug = slugs[variant.mode_code]
        validate_music_body(variant.template, slug, profile=profile)
        prior = PriorControlState(
            mode="music",
            is_on=True,
            brightness_pct=80,
            rgb_color=(255, 255, 255),
            music_mode=slug,
            music_model="H617C",
            music_sensitivity=50,
            music_body=variant.template,
        )
        record = DeploymentRecord(
            operation_id=uuid4(),
            config_entry_id="entry-h617c",
            diy_code=24,
            content_kind="h617a_single",
            phase=DeploymentPhase.CONFIRMED,
            compiler_version=1,
            artifact_sha256="a" * 64,
            updated_at="2026-10-20T00:00:00Z",
            target_mode="custom",
            target_model="H617C",
            source_kind="snapshot",
            selector_label="Saved",
            source_origin_kind="custom",
            source_content_hash="b" * 64,
            prior_state=prior,
        )
        records[str(record.operation_id)] = record.to_dict()
    store = InMemoryVersionedDocumentStore({"version": 2, "records": records})
    repo = EffectDeploymentRepository(store)
    snapshot = await repo.async_load()
    assert len(snapshot.records) == 7
    assert store.save_count == 0


def test_h617a_model_catalogue_preserves_type04_and_painted_contracts() -> None:
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )
    catalogue = models["H617A"]

    assert catalogue["painted_effects"] == list(H617A_PAINTED_EFFECTS)
    assert catalogue["effects"] == [family.to_dict() for family in H617A_TYPE04_FAMILIES]
    assert {
        (family.family, variation.variant) for family in H617A_TYPE04_FAMILIES for variation in family.variations
    } == {
        (0, 0),
        (0, 1),
        (0, 2),
        (1, 0),
        (1, 2),
        (2, 0),
        (2, 1),
        (2, 2),
        (3, 3),
        (3, 4),
        (3, 5),
        (4, 6),
        (4, 7),
        (4, 8),
        (8, 9),
        (8, 10),
        (9, 9),
        (9, 10),
        (10, 0),
    }
    assert [effect["id"] for effect in H617A_PAINTED_EFFECTS] == [effect.name for effect in DiyType03.Effect]


def test_h7020_editor_choices_map_to_wire_family_variants() -> None:
    assert [
        (int(variation.id), family.family, variation.variant)
        for family in H7020_DIY_FAMILIES
        for variation in family.variations
    ] == [
        (1, 0, 0),
        (2, 0, 1),
        (3, 0, 2),
        (4, 1, 0),
        (5, 1, 2),
        (6, 2, 0),
        (7, 2, 1),
        (8, 2, 2),
        (9, 3, 3),
        (10, 3, 4),
        (11, 3, 5),
        (12, 8, 9),
        (13, 8, 10),
        (14, 9, 9),
        (15, 9, 10),
        (16, 10, 0),
    ]
    assert all(family.rate_min == 1 and family.rate_max == 100 for family in H7020_DIY_FAMILIES)
    assert all(family.palette_max == (3 if family.family == 10 else 8) for family in H7020_DIY_FAMILIES)
    assert all(family.supports_multi for family in H7020_DIY_FAMILIES[:-1])
    assert not H7020_DIY_FAMILIES[-1].supports_multi


@pytest.mark.parametrize(
    ("template_id", "body_effect", "layer_count", "rate_min", "rate_max", "rate_default"),
    [
        (17, 89, 5, 150, 250, 248),
        (18, 89, 5, 150, 250, 248),
        (19, 90, 2, 150, 253, 202),
    ],
)
def test_h7020_params_v2_template_contracts(
    template_id: int,
    body_effect: int,
    layer_count: int,
    rate_min: int,
    rate_max: int,
    rate_default: int,
) -> None:
    contract = next(contract for contract in H7020_NATIVE_DIY_CONTRACTS if contract.template_id == template_id)
    template = next(
        template
        for template in H7020_NATIVE_DIY_TEMPLATES
        if isinstance(template.content, LayeredEffect) and template.content.native_diy == template_id
    )
    content = template.content
    assert isinstance(content, LayeredEffect)
    assert (contract.body_effect, contract.upload_subtype, contract.layer_count) == (body_effect, 2, layer_count)
    assert (contract.rate_min, contract.rate_max, contract.rate_default) == (rate_min, rate_max, rate_default)
    assert len(content.layers) == layer_count
    rates = (
        [layer.selected_movement.speed for layer in content.layers]
        if template_id != 19
        else [
            value
            for layer in content.layers
            for value in (layer.colour_speed, *(pattern.change_speed for pattern in layer.brightness_patterns))
        ]
    )
    assert set(rates) == {rate_default}
    if template_id != 19:
        seed = next(seed for candidate, _effect, _label, seed in H7020_NATIVE_DIY_SEEDS if candidate == template_id)
        assert encode_workshop_effect("H617A", content) == base64.b64decode(seed)


def test_h617e_model_catalogue_reuses_h617a_effects_with_h617e_profiles() -> None:
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )
    catalogue = models["H617E"]
    templates = cast(list[dict[str, Any]], catalogue["templates"])

    assert catalogue["sku"] == "H617E"
    assert catalogue["painted_effects"] == list(H617A_PAINTED_EFFECTS)
    assert catalogue["effects"] == [
        {key: value for key, value in family.to_dict().items() if key != "palette_max"}
        for family in H617A_TYPE04_FAMILIES
    ]
    assert not any(template["content"].get("native_diy") for template in templates)
    assert {
        template["content"]["model"] for template in templates if template["content"]["kind"] == "music_profile"
    } == {"H617E"}


def test_native_music_modes_are_derived_from_profiles_and_slug_catalogue() -> None:
    def expected_modes(model: str) -> list[dict[str, str]]:
        return [
            {
                "id": slug,
                "label": slug.replace("_", " ").title(),
            }
            for slug in MODEL_PROFILES[model].music_modes
            if slug in MUSIC_MODE_SLUGS
        ]

    assert [mode.to_dict() for mode in H617A_NATIVE_MUSIC_MODES] == expected_modes("H617A")
    assert [mode.to_dict() for mode in H6199_NATIVE_MUSIC_MODES] == expected_modes("H6199")
    assert all(mode.id != "custom" for mode in (*H617A_NATIVE_MUSIC_MODES, *H6199_NATIVE_MUSIC_MODES))
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )
    assert models["H617A"]["music_modes"] == expected_modes("H617A")


def test_palette_music_families_remain_single_layer_effects_for_both_models() -> None:
    for families in (H617A_TYPE04_FAMILIES, H6199_PALETTE_DIY_FAMILIES):
        music = next(family for family in families if family.id == "music")

        assert music.label == "Music"
        assert music.rate == "sensitivity"
        assert music.category == "single_layer"
        assert all(family.to_dict()["category"] == "single_layer" for family in families)


def test_h6199_model_catalogue_exposes_confirmed_palette_music_and_video_entries() -> None:
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )
    catalogue = models["H6199"]

    assert catalogue["painted_effects"] == []
    assert catalogue["effects"] == [family.to_dict() for family in H6199_PALETTE_DIY_FAMILIES]
    assert [mode.to_dict() for mode in H6199_VIDEO_MODES] == [
        {"id": "movie", "label": "Movie"},
        {"id": "game", "label": "Game"},
    ]
    assert catalogue["music_modes"] == [mode.to_dict() for mode in H6199_NATIVE_MUSIC_MODES]
    assert catalogue["video_modes"] == [mode.to_dict() for mode in H6199_VIDEO_MODES]
    assert catalogue["templates"] == [template.to_dict() for template in H6199_CATALOGUE_TEMPLATES]
    assert catalogue["supports"] == {
        "multi": "unsupported",
        "advanced": "supported",
        "workshop": "supported",
    }
    assert catalogue["apply"] == {
        "painted": "unsupported",
        "single": "unsupported",
        "multi": "unsupported",
        "palette_diy": "supported",
        "workshop": "supported",
    }


def test_h7020_catalogue_exposes_exact_music_roster_and_rhythm_response() -> None:
    catalogue = MODEL_EFFECT_CATALOGUES["H7020"].to_dict()
    music_settings = cast(dict[str, dict[str, Any]], catalogue["music_settings"])

    assert catalogue["music_modes"] == [mode.to_dict() for mode in H7020_NATIVE_MUSIC_MODES]
    rhythm = music_settings["rhythm"]
    assert {
        key: rhythm[key] for key in ("available", "style", "calm_default", "colour", "palette_size", "parameters")
    } == {
        "available": True,
        "style": False,
        "calm_default": False,
        "colour": True,
        "palette_size": 0,
        "parameters": {
            "response": {
                "kind": "select",
                "default": "soft",
                "min": 0,
                "max": 0,
                "options": ["dynamic", "soft"],
            }
        },
    }
    assert all(music_settings[mode.id]["parameters"] == {} for mode in H7020_NATIVE_MUSIC_MODES if mode.id != "rhythm")


def test_h6022_studio_catalogue_exposes_exact_music_parameters() -> None:
    settings = cast(dict[str, dict[str, Any]], MODEL_EFFECT_CATALOGUES["H6022"].to_dict()["music_settings"])

    assert settings["spectrum"]["parameters"] == {
        "gradient": {"kind": "switch", "default": True, "min": 0, "max": 0, "options": []}
    }
    assert settings["rolling"]["parameters"] == {
        "gradient": {"kind": "switch", "default": True, "min": 0, "max": 0, "options": []},
        "direction": {"kind": "select", "default": "up", "min": 0, "max": 0, "options": ["up", "down"]},
    }
    assert settings["separation"]["parameters"] == settings["spectrum"]["parameters"]
    assert settings["hopping"]["parameters"] == {
        "gradient": {"kind": "switch", "default": False, "min": 0, "max": 0, "options": []}
    }
    assert settings["fountain"]["parameters"] == settings["rolling"]["parameters"]
    assert settings["meteor"]["parameters"] == {
        "direction": {
            "kind": "select",
            "default": "left",
            "min": 0,
            "max": 0,
            "options": ["left", "right"],
        }
    }
    assert settings["energetic"]["parameters"] == settings["rhythm"]["parameters"] == {}


def test_music_availability_reuses_validation_only_for_equivalent_profiles(monkeypatch) -> None:
    profile = replace(MODEL_PROFILES["H617A"], name="catalogue-availability-cache")
    resolve = Mock(wraps=music_commands.resolve_music_profile)
    monkeypatch.setattr(music_commands, "resolve_music_profile", resolve)
    assert music_commands.music_default_available("H617A", "rhythm", profile=profile)
    assert music_commands.music_default_available("H617A", "rhythm", profile=replace(profile))
    assert resolve.call_count == 1
    narrowed = replace(profile, music_modes=())
    assert not music_commands.music_default_available("H617A", "rhythm", profile=narrowed)
    assert not music_commands.music_default_available("H617A", "rhythm", profile=replace(narrowed))
    assert resolve.call_count == 2


def test_release_capability_contract_covers_every_preview_workflow() -> None:
    expected = {
        "H617A": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.EDITED_PALETTE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.PAINTED,
            CapabilityWorkflow.SINGLE,
            CapabilityWorkflow.MULTI,
            CapabilityWorkflow.NATIVE_MUSIC,
            CapabilityWorkflow.ADVANCED,
            CapabilityWorkflow.WORKSHOP,
        },
        "H612A": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.EDITED_PALETTE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.PAINTED,
            CapabilityWorkflow.SINGLE,
            CapabilityWorkflow.MULTI,
            CapabilityWorkflow.NATIVE_MUSIC,
            CapabilityWorkflow.ADVANCED,
            CapabilityWorkflow.WORKSHOP,
        },
        "H8604": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.EDITED_PALETTE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.PAINTED,
            CapabilityWorkflow.SINGLE,
            CapabilityWorkflow.MULTI,
            CapabilityWorkflow.NATIVE_MUSIC,
            CapabilityWorkflow.VIDEO,
            CapabilityWorkflow.ADVANCED,
            CapabilityWorkflow.WORKSHOP,
        },
        "H6199": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.EDITED_PALETTE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.PALETTE_DIY,
            CapabilityWorkflow.NATIVE_MUSIC,
            CapabilityWorkflow.VIDEO,
            CapabilityWorkflow.ADVANCED,
            CapabilityWorkflow.WORKSHOP,
        },
        "H6179": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.SINGLE,
            CapabilityWorkflow.MULTI,
            CapabilityWorkflow.NATIVE_MUSIC,
        },
        "H7020": {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.SINGLE,
            CapabilityWorkflow.MULTI,
            CapabilityWorkflow.ADVANCED,
            CapabilityWorkflow.NATIVE_MUSIC,
        },
    }

    for model, workflows in expected.items():
        model_contract = [capability for capability in RELEASE_CAPABILITY_CONTRACT if capability.model == model]
        declared = {capability.workflow for capability in model_contract}
        assert declared == workflows
        assert len(model_contract) == len(workflows)


def test_release_capability_contract_declares_routes_for_every_registered_model() -> None:
    # A profile opts out of Effect Studio only by declaring an empty workflow set; every other model needs routes.
    assert {capability.model for capability in RELEASE_CAPABILITY_CONTRACT} == {
        model for model, profile in MODEL_PROFILES.items() if profile.effect_workflows != frozenset()
    }

    approved = {
        "H600A",
        "H6046",
        "H6053",
        "H605C",
        "H6072",
        "H6179",
        "H6181",
        "H6182",
        "H6199",
        "H7020",
        "H7029",
        "H7025",
    }
    assert approved == {
        model
        for model, catalogue in MODEL_EFFECT_CATALOGUES.items()
        if catalogue.diy_destination_policy == "explicit_destination"
    }
    for model, catalogue in MODEL_EFFECT_CATALOGUES.items():
        expected = (
            SelectorPolicy.APPROVED_DISPOSABLE
            if catalogue.diy_destination_policy == "explicit_destination"
            else SelectorPolicy.FIXED
        )
        assert release_selector_policy(model) is expected

    assert release_content_reference_model("h617a_single") == LEGACY_CATALOGUE_SKU
    h6179 = release_projection_capability("H6179", "h617a_single")
    h6199 = release_projection_capability("H6199", "h617a_single")
    shared = release_projection_capability("H6053", "h617a_single")
    assert h6179 is not None and h6179.content_projection is ContentProjection.TYPED_DIY
    assert h6199 is not None and h6199.content_projection is ContentProjection.PALETTE_DIY
    assert shared is not None and shared.content_projection is ContentProjection.GENERIC_DIY
    assert release_selector_policy("H6179", CapabilityWorkflow.NATIVE_SCENES) is (
        SelectorPolicy.CATALOGUE_SELECTOR_ONLY
    )
    retained = release_capability("H6053", CapabilityWorkflow.WORKSHOP)
    assert retained is not None and retained.upload_carriers == frozenset({"rgb", "rgbic_v1", "rgbic_v2"})
    assert release_capabilities_for_model("H8604")


def test_h8604_release_capabilities_are_visible_unverified_and_fail_closed_by_pact() -> None:
    expected_routes = {
        CapabilityWorkflow.NATIVE_SCENES: (
            "scene_builtin",
            ApplicationRoute.STUDIO_SCENE_APPLY,
            CompilerDeployerStrategy.NATIVE_EFFECT_SELECTION,
        ),
        CapabilityWorkflow.EDITED_PALETTE_SCENES: (
            "scene_palette",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.MODEL_SCENE_ENGINE,
        ),
        CapabilityWorkflow.LAYERED_SCENES: (
            "scene_layered",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.MODEL_SCENE_ENGINE,
        ),
        CapabilityWorkflow.PAINTED: (
            "h617a_painted",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.A3_EFFECT_UPLOAD,
        ),
        CapabilityWorkflow.SINGLE: (
            "h617a_single",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.A3_EFFECT_UPLOAD,
        ),
        CapabilityWorkflow.MULTI: (
            "h617a_multi",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.A3_EFFECT_UPLOAD,
        ),
        CapabilityWorkflow.NATIVE_MUSIC: (
            "music_profile",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.COORDINATOR_WRITER,
        ),
        CapabilityWorkflow.VIDEO: (
            "video_profile",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.COORDINATOR_WRITER,
        ),
        CapabilityWorkflow.ADVANCED: (
            "advanced",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.MODEL_SCENE_ENGINE,
        ),
        CapabilityWorkflow.WORKSHOP: (
            "workshop",
            ApplicationRoute.HOME_ASSISTANT_CONTROL,
            CompilerDeployerStrategy.MODEL_SCENE_ENGINE,
        ),
    }
    capabilities = release_capabilities_for_model("H8604")

    assert {
        capability.workflow: (
            capability.persistent_content_kind,
            capability.application_route,
            capability.compiler_deployer_strategy,
        )
        for capability in capabilities
    } == expected_routes
    assert all(
        capability.frontend_visibility is FrontendVisibility.VISIBLE
        and capability.verification_confidence is VerificationConfidence.UNVERIFIED
        and capability.selector_policy is SelectorPolicy.FIXED
        for capability in capabilities
    )
    assert release_selector_policy("H8604") is SelectorPolicy.FIXED
    assert release_capability("H8604", CapabilityWorkflow.PALETTE_DIY) is None

    visible_payload = cast(list[dict[str, Any]], frontend_release_capabilities("H8604"))
    visible = {capability["id"] for capability in visible_payload}
    assert visible == {workflow.value for workflow in expected_routes}
    for pact in ((1, 1), (2, 1), (3, 1)):
        profile = device_profile("H8604", *pact)
        payload = cast(list[dict[str, Any]], frontend_release_capabilities("H8604", profile=profile))
        assert {capability["id"] for capability in payload} == visible
    assert frontend_release_capabilities("H8604", profile=device_profile("H8604", 4, 1)) == []


def test_model_visible_capabilities_declare_application_and_evidence_strategies() -> None:
    visible = [
        capability
        for capability in RELEASE_CAPABILITY_CONTRACT
        if capability.frontend_visibility is FrontendVisibility.VISIBLE
    ]

    assert visible
    assert all(isinstance(capability.application_route, ApplicationRoute) for capability in visible)
    assert all(isinstance(capability.compiler_deployer_strategy, CompilerDeployerStrategy) for capability in visible)
    assert all(isinstance(capability.verification_confidence, VerificationConfidence) for capability in visible)
    assert all(capability.persistent_content_kind for capability in visible)


def test_release_capability_contract_routes_saved_effects_through_home_assistant() -> None:
    h617a_painted = release_capability("H617A", CapabilityWorkflow.PAINTED)
    h617a_single = release_capability("H617A", CapabilityWorkflow.SINGLE)
    h617a_multi = release_capability("H617A", CapabilityWorkflow.MULTI)
    h617a_scenes = release_capability("H617A", CapabilityWorkflow.NATIVE_SCENES)
    compiled_scenes = tuple(
        release_capability(model, workflow)
        for model in ("H617A", "H6199")
        for workflow in (
            CapabilityWorkflow.EDITED_PALETTE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.ADVANCED,
        )
    )
    h617a_music = release_capability("H617A", CapabilityWorkflow.NATIVE_MUSIC)
    h6199_music = release_capability("H6199", CapabilityWorkflow.NATIVE_MUSIC)
    h6199_video = release_capability("H6199", CapabilityWorkflow.VIDEO)
    h6199_diy = release_capability("H6199", CapabilityWorkflow.PALETTE_DIY)

    assert all(
        capability is not None
        and capability.application_route is ApplicationRoute.HOME_ASSISTANT_CONTROL
        and capability.compiler_deployer_strategy is CompilerDeployerStrategy.GENERIC_DIY_ENGINE
        and capability.to_diagnostics_dict()["compiler_deployer_strategy"] == "h617a_custom_engine"
        and capability.verification_confidence is VerificationConfidence.SELECTION_ONLY
        for capability in (h617a_painted, h617a_single, h617a_multi)
    )
    assert h617a_scenes is not None
    assert h617a_scenes.application_route is ApplicationRoute.STUDIO_SCENE_APPLY
    assert h617a_scenes.compiler_deployer_strategy is CompilerDeployerStrategy.NATIVE_EFFECT_SELECTION
    assert h617a_music is not None
    assert h617a_music.application_route is ApplicationRoute.HOME_ASSISTANT_CONTROL
    assert h617a_music.compiler_deployer_strategy is CompilerDeployerStrategy.COORDINATOR_WRITER
    assert h617a_music.verification_confidence is VerificationConfidence.SELECTION_ONLY
    assert all(
        capability is not None
        and capability.application_route is ApplicationRoute.HOME_ASSISTANT_CONTROL
        and capability.compiler_deployer_strategy is CompilerDeployerStrategy.MODEL_SCENE_ENGINE
        and capability.verification_confidence is VerificationConfidence.SELECTION_ONLY
        for capability in compiled_scenes
    )
    assert all(
        capability is not None
        and capability.application_route is ApplicationRoute.HOME_ASSISTANT_CONTROL
        and capability.compiler_deployer_strategy is CompilerDeployerStrategy.COORDINATOR_WRITER
        and capability.verification_confidence is VerificationConfidence.STATE_CONFIRMED
        for capability in (h6199_music, h6199_video)
    )
    assert h6199_diy is not None
    assert h6199_diy.application_route is ApplicationRoute.HOME_ASSISTANT_CONTROL
    assert h6199_diy.compiler_deployer_strategy is CompilerDeployerStrategy.PALETTE_DIY_ENGINE
    assert h6199_diy.verification_confidence is VerificationConfidence.SELECTION_ONLY


def test_catalogue_apply_support_and_visible_workflows_derive_from_release_contract() -> None:
    apply_workflows = {
        "painted": CapabilityWorkflow.PAINTED,
        "single": CapabilityWorkflow.SINGLE,
        "multi": CapabilityWorkflow.MULTI,
        "palette_diy": CapabilityWorkflow.PALETTE_DIY,
        "workshop": CapabilityWorkflow.WORKSHOP,
    }
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )

    for model, catalogue in models.items():
        assert catalogue["workflows"] == frontend_release_capabilities(model)
        for field, workflow in apply_workflows.items():
            assert (
                cast(dict[str, str], catalogue["apply"])[field]
                == studio_apply_capability_state(
                    model,
                    workflow,
                ).value
            )


def test_capability_state_distinguishes_visibility_from_deployability(monkeypatch) -> None:
    assert workflow_capability_state("H617A", CapabilityWorkflow.ADVANCED) is CapabilityState.SUPPORTED
    assert workflow_capability_state("H6199", CapabilityWorkflow.ADVANCED) is CapabilityState.SUPPORTED
    assert studio_apply_capability_state("H6199", CapabilityWorkflow.PALETTE_DIY) is CapabilityState.SUPPORTED
    assert studio_apply_capability_state("H617A", CapabilityWorkflow.WORKSHOP) is CapabilityState.SUPPORTED
    assert studio_apply_capability_state("H6199", CapabilityWorkflow.WORKSHOP) is CapabilityState.SUPPORTED
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.effect_contracts.RELEASE_CAPABILITY_CONTRACT",
        tuple(
            replace(
                capability,
                application_route=ApplicationRoute.NONE,
                verification_confidence=VerificationConfidence.UNVERIFIED,
            )
            if capability.model == "H617A" and capability.workflow is CapabilityWorkflow.MULTI
            else capability
            for capability in RELEASE_CAPABILITY_CONTRACT
        ),
    )
    catalogue = MODEL_EFFECT_CATALOGUES["H617A"]
    payload = catalogue.to_dict()
    assert cast(dict[str, str], payload["supports"])["multi"] == "evidence_gap"
    assert cast(dict[str, str], payload["apply"])["multi"] == "unsupported"
    narrowed = catalogue.to_dict(profile=replace(MODEL_PROFILES["H617A"], effect_workflows=frozenset({"single"})))
    assert (
        cast(dict[str, str], narrowed["supports"])["multi"]
        == cast(dict[str, str], narrowed["apply"])["multi"]
        == "unsupported"
    )


def test_workshop_protocol_fixtures_decode_embedded_payloads() -> None:
    for model in ("H617A", "H6199"):
        for template in WORKSHOP_PROTOCOL_FIXTURES:
            content = template.content(model)

            assert content.model == model
            assert content.raw_param
            assert content.template == template.id


def test_product_catalogues_do_not_expose_protocol_fixtures_as_starters() -> None:
    models = cast(
        dict[str, dict[str, JsonValue]],
        custom_effect_catalogue_payload()["models"],
    )

    assert all(catalogue["workshop_templates"] == [] for catalogue in models.values())


def test_catalogue_templates_expose_canonical_sidebar_defaults() -> None:
    paint = resolve_catalogue_template("H617A", "template:paint").to_dict()
    assert paint == {
        "id": "template:paint",
        "label": "Paint",
        "category": "single-layer",
        "content": {
            "kind": "h617a_painted",
            "effect": "clockwise",
            "speed": 50,
            "brightness": 100,
            "segments": [None] * 15,
        },
    }
    assert resolve_catalogue_template("H617A", "template:music:rhythm").to_dict()["content"] == {
        "kind": "music_profile",
        "model": "H617A",
        "mode": "rhythm",
        "sensitivity": 99,
        "colour": None,
        "calm": False,
        "parameters": {},
    }
    assert resolve_catalogue_template("H6199", "template:video:movie").to_dict()["content"] == {
        "kind": "video_profile",
        "model": "H6199",
        "mode": "movie",
        "full_screen": True,
        "saturation": 50,
        "sound_effects": False,
        "sound_effects_softness": 50,
        "white_balance_position": 17,
        "relative_brightness": {"left": 100, "top": 100, "right": 100, "bottom": 100},
        "blank_screen": False,
    }


def test_catalogue_template_identity_rejects_cross_template_content() -> None:
    canonical = resolve_catalogue_template("H617A", "template:single:0:0")
    assert validate_catalogue_template_identity("H617A", canonical.id, canonical.content) is canonical

    with pytest.raises(ValueError, match="structural identity"):
        validate_catalogue_template_identity(
            "H617A",
            canonical.id,
            SingleEffect(1, 0, 50, ((255, 0, 0),)),
        )
    with pytest.raises(ValueError, match="structural identity"):
        validate_catalogue_template_identity(
            "H617A",
            canonical.id,
            MusicProfile("H617A", "rhythm", 99),
        )


@pytest.mark.parametrize("grammar", ["H617A", "H6199", None, "unknown"])
def test_single_template_requires_effect_grammar_without_granting_catalogue(monkeypatch, grammar):
    model = "H7000"
    monkeypatch.setitem(
        MODEL_PROFILES, model, replace(MODEL_PROFILES["H617A"], effect_grammar=grammar, scene_catalogue_sku=None)
    )
    family = H617A_TYPE04_FAMILIES[0]
    if grammar in {"H617A", "H6199"}:
        content = _single_template(model, family).content
        assert isinstance(content, SingleEffect if grammar == "H617A" else PaletteDiyEffect)
        if isinstance(content, PaletteDiyEffect):
            assert content.model == model
    else:
        with pytest.raises(ValueError, match="no supported single-effect grammar"):
            _single_template(model, family)
    assert model not in cast(dict[str, JsonValue], custom_effect_catalogue_payload()["models"])
    with pytest.raises(ValueError, match="no custom-effect catalogue"):
        resolve_catalogue_template(model, "template:single:0:0")


@pytest.mark.parametrize("model", [None, "H617A", "H617E", "H6199", "H6076", "H7000", "unknown"])
@pytest.mark.parametrize(
    "content",
    [
        PaintedEffect("clockwise", 50, 100, (None,) * 15),
        SingleEffect(0, 0, 50, ((255, 0, 0),)),
        MultiEffect((EffectPair(0, 0),), 50, ((255, 0, 0),)),
    ],
)
def test_basic_item_summary_preserves_admitted_target_without_product_substitution(monkeypatch, model, content):
    monkeypatch.setitem(MODEL_PROFILES, "H7000", replace(MODEL_PROFILES["H617A"], scene_catalogue_sku=None))
    item = LibraryItem.new("Basic effect", content, target_hint=TargetHint(model) if model else None)
    summary = item_summary(item)
    if model == "unknown":
        assert "model" not in summary
    else:
        assert summary["model"] == (model or "H617A")


@pytest.mark.parametrize("grammar,build", [("H617A", build_h617a_scene), ("H6199", build_h6199_scene)])
@pytest.mark.parametrize("model", ["catalogue", "H7000"])
def test_scene_expectations_preserve_wire_selector_without_requiring_catalogue(monkeypatch, grammar, build, model):
    monkeypatch.setitem(
        MODEL_PROFILES,
        "H7000",
        replace(MODEL_PROFILES[grammar], supports_scenes=False, scene_catalogue_sku=None),
    )
    name, scene = next(iter(MODEL_SCENES[grammar].items()))
    target = grammar if model == "catalogue" else model
    expected_name = name if model == "catalogue" else None
    assert expectations_from_packet(build(scene.code), target) == {
        "color_mode": (ParsedMode.SCENE, None),
        "scene_code": scene.code,
        "effect": expected_name,
        "unknown_scene_code": scene.code if expected_name is None else None,
    }
