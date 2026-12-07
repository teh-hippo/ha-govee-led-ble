import ast
import itertools
import re
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock

import pytest

from custom_components.ha_govee_led_ble import const, effect_catalogue
from custom_components.ha_govee_led_ble.const import (
    BLE_DISCOVERABLE_MODELS,
    CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS,
    CONF_EFFECT_FAMILIES,
    CONF_PREFIX_EFFECT_NAMES,
    KELVIN_RANGE_2000_9000,
    KELVIN_RANGE_2700_6500,
    MODEL_PROFILES,
    UNSUPPORTED_PROFILE,
    LegacyEffectSelectorDomain,
    ModelProfile,
    ReadDomain,
    SupportQuality,
    always_include_custom_effects_from_options,
    default_effect_families,
    device_profile,
    effect_families_from_options,
    get_profile,
    model_from_ble_name,
    prefix_effect_names_from_options,
    profile_with_physical_ic_count,
    protocol_model,
    resolve_model,
    supported_effect_categories,
)
from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
from custom_components.ha_govee_led_ble.effect_compiler import CompatibilityState, compatibility, compile_music_profile
from custom_components.ha_govee_led_ble.effect_domain import LibraryItem, MusicProfile
from custom_components.ha_govee_led_ble.effect_selector import effect_selector_entries
from custom_components.ha_govee_led_ble.music_protocol import music_code_for, music_slug_for

_MODEL_LITERAL = re.compile(r"H[0-9A-Z]{4}(?:[-_][A-Za-z0-9-]+)?\Z")
_DEDICATED_MODEL_ADAPTERS = frozenset(
    {
        "h1771_effects.py",
        "h1ab2_effects.py",
        "h607c_effects.py",
        "h60a6_effects.py",
        "h60b0_controls.py",
        "h60b0_diy.py",
        "h60b0_effects.py",
        "h60b2_effects.py",
        "h7025_effects.py",
        "projector_protocol.py",
    }
)
_SEMANTIC_GRAMMAR_FILES = frozenset(
    {
        "effect_catalogue.py",
        "effect_compiler.py",
        "effect_deployments.py",
        "effect_runtime.py",
        "light_services.py",
        "native_scenes.py",
    }
)


def _model_literals(value: ast.AST) -> tuple[str, ...]:
    if isinstance(value, ast.Constant) and isinstance(value.value, str) and _MODEL_LITERAL.fullmatch(value.value):
        return (value.value,)
    if isinstance(value, (ast.List, ast.Set, ast.Tuple)):
        return tuple(literal for item in value.elts for literal in _model_literals(item))
    return ()


def _is_model_reference(value: ast.AST) -> bool:
    return (
        isinstance(value, ast.Name)
        and value.id in {"model", "target_model"}
        or isinstance(value, ast.Attribute)
        and value.attr == "model"
    )


def _is_grammar_reference(value: ast.AST) -> bool:
    return isinstance(value, ast.Attribute) and value.attr.endswith("_grammar")


def _forbidden_model_dispatches(source: str, filename: str) -> tuple[int, ...]:
    if filename in _DEDICATED_MODEL_ADAPTERS:
        return ()
    tree = ast.parse(source)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    sites: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            values = (node.left, *node.comparators)
            if any(_is_model_reference(value) for value in values) and any(_model_literals(value) for value in values):
                sites.add(node.lineno)
        elif isinstance(node, ast.MatchValue):
            match = parents.get(node)
            while match is not None and not isinstance(match, ast.Match):
                match = parents.get(match)
            if match is not None and _is_model_reference(match.subject) and _model_literals(node.value):
                sites.add(node.lineno)
    return tuple(sorted(sites))


def _forbidden_semantic_grammar_dispatches(source: str) -> tuple[int, ...]:
    tree = ast.parse(source)
    grammar_names: set[str] = set()
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            value = node.value
            if value is None or not (
                _is_grammar_reference(value) or isinstance(value, ast.Name) and value.id in grammar_names
            ):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else (node.target,)
            for target in targets:
                if isinstance(target, ast.Name) and target.id not in grammar_names:
                    grammar_names.add(target.id)
                    changed = True
    sites: set[int] = set()
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            values = (node.left, *node.comparators)
            if any(
                _is_grammar_reference(value) or isinstance(value, ast.Name) and value.id in grammar_names
                for value in values
            ) and any(_model_literals(value) for value in values):
                sites.add(node.lineno)
        elif isinstance(node, ast.MatchValue):
            match = parents.get(node)
            while match is not None and not isinstance(match, ast.Match):
                match = parents.get(match)
            if (
                match is not None
                and (
                    _is_grammar_reference(match.subject)
                    or isinstance(match.subject, ast.Name)
                    and match.subject.id in grammar_names
                )
                and _model_literals(node.value)
            ):
                sites.add(node.lineno)
    return tuple(sorted(sites))


def _forbidden_exact_layout_dispatches(source: str) -> tuple[int, ...]:
    tree = ast.parse(source)
    return tuple(
        sorted(
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Compare)
            and any(
                isinstance(value, ast.Attribute) and value.attr == "layout" for value in (node.left, *node.comparators)
            )
            and any(
                isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value.startswith("h6022")
                for value in ast.walk(node)
            )
        )
    )


def test_shared_model_special_policy_guard_rejects_runtime_dispatch() -> None:
    root = Path(const.__file__).parent
    for path in root.rglob("*.py"):
        if "generated_protocol" in path.parts:
            continue
        source = path.read_text()
        assert "# Model-specific:" not in source
        assert not _forbidden_model_dispatches(source, path.name), path
        if path.name in _SEMANTIC_GRAMMAR_FILES:
            assert not _forbidden_semantic_grammar_dispatches(source), path
        if path.name in {"music_commands.py", "protocol_music_params.py"}:
            assert not _forbidden_exact_layout_dispatches(source), path


@pytest.mark.parametrize(
    "source",
    [
        'def injected(model):\n    return model == "H617A"\n',
        'def injected(model):\n    return model in {"H617A", "H6199"}\n',
        'def injected(model):\n    match model:\n        case "H617A":\n            return True\n    return False\n',
    ],
)
def test_shared_model_policy_guard_detects_mutation(source: str) -> None:
    assert _forbidden_model_dispatches(source, "protocol_commands.py")


@pytest.mark.parametrize(
    "source",
    [
        'def injected(profile):\n    grammar = profile.effect_grammar\n    return grammar == "H6199"\n',
        (
            "def injected(profile):\n    grammar = profile.effect_grammar\n"
            '    match grammar:\n        case "H6199":\n            return True\n'
            "    return False\n"
        ),
    ],
)
def test_shared_model_policy_guard_detects_grammar_mutation(source: str) -> None:
    assert _forbidden_semantic_grammar_dispatches(source)


def test_exact_music_layout_guard_detects_mutation() -> None:
    assert _forbidden_exact_layout_dispatches(
        'def injected(variant):\n    return variant.layout == "h6022_music_body"\n'
    )


def test_segment_count_and_supports_segments():
    assert MODEL_PROFILES["H617A"].segment_count == 15
    assert MODEL_PROFILES["H6199"].segment_count == 15
    assert MODEL_PROFILES["H617A"].segment_group_count == 5
    assert MODEL_PROFILES["H6199"].segment_group_count == 4
    assert MODEL_PROFILES["H617A"].supports_segments
    # Both models paint segments. The H6199 was gated off until its writes were
    # reproduced byte for byte, whole-strip and per-segment, including the union frame that proves
    # the field is a mask and not an index.
    assert MODEL_PROFILES["H6199"].supports_segments


def test_supports_segments_defaults_false():
    assert ModelProfile("x").segment_count == 0
    assert not ModelProfile("x").supports_segments
    assert ModelProfile("x").command_grammar is None
    assert ModelProfile("x").status_grammar is None


def test_legacy_effect_selector_routes_are_unambiguous():
    route = ("route", LegacyEffectSelectorDomain.DIY)
    with pytest.raises(ValueError, match="must be unique"):
        ModelProfile("x", legacy_effect_selector_domains=(route, route))


def test_legacy_effect_family_defaults_are_known():
    with pytest.raises(ValueError, match="supported families"):
        ModelProfile("x", legacy_effect_family_defaults=frozenset({"unknown"}))


@pytest.mark.parametrize(
    ("model", "command_grammar", "status_grammar"),
    [
        ("H617A", "H617A", "H617A"),
        ("H617E", "H617A", "H617A"),
        ("H6076", "H617A", "H6076"),
        ("H6199", "H6199", "H6199"),
    ],
)
def test_existing_profiles_preserve_both_directional_grammars(model, command_grammar, status_grammar):
    assert get_profile(model).command_grammar == command_grammar
    assert get_profile(model).status_grammar == status_grammar


def test_h617a_and_h617e_share_wire_behaviour_but_keep_exact_product_profiles():
    h617a = MODEL_PROFILES["H617A"]
    h617e = MODEL_PROFILES["H617E"]
    assert h617e is not h617a
    assert h617e.name == "H617E LED Strip"
    assert h617e.support_quality is SupportQuality.SUPPORTED
    assert h617e.scene_catalogue_sku == "H617E"
    assert h617e.read_domains == h617a.read_domains
    assert h617e.supports_scenes
    assert h617e.supports_music_mode
    assert len(h617e.music_modes) == 11
    assert h617e.segment_count == 15
    assert h617e.supports_segments
    assert h617e.supports_advanced_effects
    assert h617e.supports_multi_layered_effects
    assert h617e.connection_idle_timeout == 3.0
    assert resolve_model("H617E") == "H617E"
    assert protocol_model("H617E") == "H617A"
    assert h617e.command_grammar == h617e.status_grammar == "H617A"
    assert h617e.effect_grammar == h617a.effect_grammar == "H617A"
    assert h617e.physical_ic_count == 30
    assert h617e.scene_identity_fields == frozenset({"fw_version", "hw_version"})
    assert h617e.supports_segment_color_temperature
    assert h617e.revision_policy == "h617e_goods_type_70_scene"
    assert h617e.static_readback_gradual
    assert h617e.boolean_controls == frozenset({"gradual"})


def test_h617c_is_an_exact_isolated_profile_with_its_own_status_grammar_and_30_ic_geometry():
    profile = MODEL_PROFILES["H617C"]

    assert profile is not MODEL_PROFILES["H617A"]
    assert profile.revision_policy == "h617c"
    assert MODEL_PROFILES["H617F"].revision_policy == "h617f"
    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.scene_catalogue_sku == "H617C"
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == ("H617A", "H617C", "H617A")
    assert (profile.segment_count, profile.segment_group_size, profile.physical_ic_count) == (15, 3, 30)
    assert profile.scene_identity_fields == frozenset({"fw_version", "hw_version"})
    assert profile.supports_segment_color_temperature
    assert profile.whole_device_mask == 0x7FFF and profile.colour_mode_query_selector == 1
    assert profile.static_readback_kelvin and profile.static_readback_zero_kelvin_is_rgb
    assert profile.static_readback_gradual and profile.boolean_controls == frozenset({"gradual"})
    assert profile.advanced_scene_carrier == (29884, 41599) and profile.advanced_diy_selector == 402
    assert (
        profile.diy_requires_upload_ack and profile.music_upload_before_selector and profile.music_requires_upload_ack
    )
    assert len(profile.music_modes) == 11 and profile.music_variants


def test_h6022_is_an_exact_experimental_profile_with_its_own_catalogue_and_effect_grammar():
    profile = MODEL_PROFILES["H6022"]

    assert profile.support_quality is SupportQuality.EXPERIMENTAL
    assert profile.confirmation_issue == 622
    assert profile.color_temp_range == (2700, 6500)
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == ("H617A", "H6022", "H6022")
    assert (profile.segment_count, profile.segment_group_size, profile.physical_ic_count) == (15, 3, 210)
    assert profile.scene_catalogue_sku == "H6022" and profile.scene_command_versions == frozenset({0})
    assert profile.supports_rgb and profile.supports_color_temperature
    assert profile.kelvin_renders_device_white
    assert profile.supports_segment_writes and profile.supports_segment_brightness
    assert profile.supports_scenes and profile.supports_custom_effects and profile.supports_music_mode
    assert profile.music_modes == (
        "energetic",
        "rhythm",
        "spectrum",
        "rolling",
        "separation",
        "hopping",
        "fountain",
        "meteor",
    )
    assert profile.music_grammar == "H6022" and len(profile.music_variants) == 8
    assert profile.music_upload_before_selector and profile.music_requires_upload_ack
    assert profile.music_params_require_activation
    assert not profile.supports_music_color


def test_h617f_uses_exact_scene_catalogue_with_h617a_wire_grammars():
    profile = MODEL_PROFILES["H617F"]

    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.scene_catalogue_sku == "H617F"
    assert profile.command_grammar == profile.status_grammar == profile.effect_grammar == "H617A"
    assert profile.physical_ic_count == 45
    assert profile.scene_identity_fields == frozenset({"fw_version", "hw_version"})
    assert profile.supports_segment_color_temperature


@pytest.mark.parametrize("pact", [(2, 1), (3, 1)])
@pytest.mark.parametrize(
    ("firmware", "hardware", "modern"),
    [
        (None, None, False),
        ("1.06.00", None, False),
        (None, "1.00.02", False),
        ("1.05.99", "1.00.02", False),
        ("1.06.00", "1.00.01", False),
        ("1.06.00", "1.00.02", True),
        ("3.01.00", "3.01.01", True),
    ],
)
def test_rgbic_readback_revision_keeps_independently_supported_writes(pact, firmware, hardware, modern):
    profile = device_profile("H618A", *pact, firmware=firmware, hardware=hardware)
    assert profile.status_grammar == ("H618A" if modern else "H618A-legacy")
    assert profile.segment_group_size == (3 if modern else 4)
    assert profile.rgbic_scene_v0 is not modern
    assert profile.scene_command_versions == ({0, 1} if modern else {0})
    assert profile.supports_rgb and profile.supports_color_temperature
    assert profile.supports_segment_brightness and profile.supports_segment_color_temperature
    assert profile.segment_count == profile.physical_ic_count == 15
    assert profile.music_modes == MODEL_PROFILES["H618A"].music_modes
    assert not profile.boolean_controls and not profile.light_sources
    assert profile.can_read(ReadDomain.SEGMENTS) is (firmware is not None and hardware is not None)


def test_h618a_pact3_hardware_uses_complete_readback_without_modern_scene_conversion():
    profile = device_profile("H618A", 3, 1, firmware="1.00.11", hardware="3.08.01")

    assert profile.status_grammar == "H618A-pact3"
    assert profile.segment_group_size == 4
    assert profile.outbound_transform is None
    assert profile.rgbic_scene_v0
    assert profile.scene_command_versions == {0}


@pytest.mark.parametrize(
    ("firmware", "hardware", "modern", "readable"),
    [
        (None, None, False, False),
        ("1.06.00", None, False, False),
        (None, "1.00.02", False, False),
        ("1.05.99", "1.00.02", False, True),
        ("1.06.00", "1.00.01", False, True),
        ("1.06.00", "1.00.02", True, True),
        ("3.01.00", "3.01.01", True, True),
    ],
)
def test_h619a_segment_readback_uses_revision_correct_page_grammar(firmware, hardware, modern, readable):
    profile = device_profile("H619A", 2, 1, firmware=firmware, hardware=hardware)

    assert profile.status_grammar == ("H619A" if modern else "H619A-legacy")
    assert profile.segment_group_size == (3 if modern else 4)
    assert profile.rgbic_scene_v0 is not modern
    assert profile.can_read(ReadDomain.SEGMENTS) is readable
    assert profile.outbound_transform is None
    assert (profile.status_query_transform is None) is modern
    assert profile.supports_rgb and profile.supports_color_temperature
    assert profile.supports_segment_writes and profile.supports_segment_brightness
    assert profile.supports_scenes and profile.supports_custom_effects and profile.music_modes


def test_h619a_control_compatibility_is_limited_to_segment_readback():
    modern = device_profile("H619A", 2, 1, firmware="1.06.00", hardware="1.00.02")
    legacy = device_profile("H619A", 2, 1, firmware="1.05.99", hardware="1.00.02")

    assert const.same_control_profile(modern, legacy)
    assert not const.same_control_profile(modern, replace(legacy, segment_count=9))
    assert not const.same_control_profile(modern, replace(legacy, supports_rgb=False))
    assert not const.same_control_profile(modern, replace(legacy, outbound_transform=lambda packet: packet))
    assert not const.same_control_profile(modern, replace(legacy, read_domains=legacy.read_domains | {ReadDomain.MODE}))


def test_support_quality_has_only_supported_and_experimental_states():
    assert set(SupportQuality) == {SupportQuality.EXPERIMENTAL, SupportQuality.SUPPORTED}
    assert const.H6199_PACT1_PROFILE.support_quality is SupportQuality.SUPPORTED
    assert UNSUPPORTED_PROFILE.support_quality is SupportQuality.EXPERIMENTAL
    assert {
        model for model, profile in MODEL_PROFILES.items() if profile.support_quality is SupportQuality.SUPPORTED
    } == {
        "H1A42",
        "H1AB2",
        "H1771",
        "H600A",
        "H601C",
        "H6046",
        "H605C",
        "H6072",
        "H607C",
        "H6076",
        "H6097",
        "H6099",
        "H60A1",
        "H60A6",
        "H60B0",
        "H60B2",
        "H6102",
        "H6125",
        "H6127",
        "H612A",
        "H6138",
        "H6159",
        "H617A",
        "H617C",
        "H617E",
        "H617F",
        "H618A",
        "H6181",
        "H6182",
        "H619A",
        "H6199",
        "H61F5",
        "H66A0",
        "H7020",
        "H7025",
        "H7029",
    }
    assert {
        model for model, profile in MODEL_PROFILES.items() if profile.support_quality is SupportQuality.EXPERIMENTAL
    } == {
        "H1A43",
        "H6053",
        "H6020",
        "H6022",
        "H6093",
        "H6117",
        "H6139",
        "H6179",
        "H6195",
        "H61E5",
        "H705A",
        "H70C2",
        "H8604",
    }


@pytest.mark.parametrize("pact", [(1, 1), (2, 1), (2, 2), (None, None), (3, 7)])
def test_h607c_pact_admission_keeps_its_zones_and_does_not_invent_version_gates(pact):
    profile = device_profile("H607C", *pact, firmware="1.01.06.13", hardware="3.04.01 1.04.01/1.06.24")
    known = pact in {(1, 1), (2, 1), (2, 2)}
    assert profile.supports_rgb is known
    assert profile.supports_scenes is known
    assert bool(profile.music_modes) is known
    assert bool(profile.boolean_controls) is known
    assert profile.supports_power_on_behaviour is known
    assert profile.native_zones == (("pole", 8, 144), ("base", 5, 30))
    assert profile.segment_group_count == (4 if known else 0) and profile.can_read(ReadDomain.SEGMENTS) is known
    assert profile.confirmation_issue == 511 and profile.support_quality is SupportQuality.SUPPORTED
    if known:
        assert profile == MODEL_PROFILES["H607C"]


def test_h6125_is_an_exact_supported_profile_on_the_shared_dreamcolor_route():
    profile = MODEL_PROFILES["H6125"]

    assert profile.support_quality is SupportQuality.SUPPORTED
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == ("H617A", "H6125", "H617A")
    assert profile.scene_catalogue_sku == "H6125" and "H6125" in BLE_DISCOVERABLE_MODELS
    assert (profile.segment_count, profile.segment_group_size, profile.physical_ic_count) == (15, 3, 50)
    assert profile.a1_diy_selector == 0xFE and profile.colour_mode_query_selector == 1
    assert len(profile.music_modes) == 11 and profile.music_variants
    assert profile.supports_advanced_effects and not profile.supports_video_mode
    assert profile.brightness_wire_range is None and profile.outbound_transform is None
    assert supported_effect_categories("H6125") == ("scenes", "effects", "multi_layered", "reactive", "advanced")


def test_h61e5_is_an_exact_experimental_profile_on_the_h61d3_route():
    profile = MODEL_PROFILES["H61E5"]
    assert profile.support_quality is SupportQuality.EXPERIMENTAL and profile.confirmation_issue == 731
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == (
        "H617A",
        "H61F5",
        "H617A",
    )
    assert profile.music_grammar == "H61F5"
    assert (profile.physical_ic_count, profile.physical_ic_capacity) == (36, 36)
    assert (profile.segment_count, profile.segment_count_ic_divisor, profile.segment_count_capacity) == (12, 3, 12)
    assert (profile.segment_group_size, profile.color_temp_range) == (4, KELVIN_RANGE_2700_6500)
    assert profile.supports_segment_writes and profile.supports_segment_brightness
    assert not profile.supports_segment_color_temperature
    assert profile.static_palette_recovery and profile.static_palette_readback_in_effects
    assert profile.music_modes == (
        "energetic",
        "rhythm",
        "spectrum",
        "rolling",
        "separation",
        "hopping",
        "piano_keys",
        "fountain",
        "day_and_night",
        "bloom",
        "shiny",
    )
    assert len(profile.music_variants) == 11
    assert profile.scene_catalogue_sku == "H61E5" and "H61E5" in BLE_DISCOVERABLE_MODELS
    assert profile.scene_command_versions == frozenset({0, 1}) and profile.rgbic_scene_v0 is False
    assert supported_effect_categories("H61E5") == (
        "scenes",
        "effects",
        "multi_layered",
        "reactive",
        "advanced",
    )


@pytest.mark.parametrize("model", ["H6138", "H6139", "H6159", "H6181", "H6182", "H6199"])
@pytest.mark.parametrize("pact", [(None, None), (1, None), (None, 1)])
def test_pact_revision_families_fail_closed_without_complete_identity(model, pact):
    profile = device_profile(model, *pact)
    independent_identity = {
        ReadDomain.FIRMWARE,
        ReadDomain.HARDWARE,
        ReadDomain.SUBORDINATE_20,
        ReadDomain.SUBORDINATE_21,
    }

    assert profile.command_operations == frozenset({"power"})
    assert profile.read_domains == (
        frozenset({ReadDomain.POWER}) | get_profile(model).read_domains & independent_identity
    )
    assert profile.setup_required_read_domains == frozenset({ReadDomain.POWER})
    assert not profile.supports_rgb
    assert not profile.supports_color_temperature
    assert not profile.supports_custom_effects
    assert not profile.supports_scenes
    assert not profile.effect_workflows


@pytest.mark.parametrize(
    ("model", "firmware", "hardware"),
    [
        ("H6138", "1.07.02", "1.00.01"),
        ("H6139", "1.07.02", "1.00.01"),
        ("H6159", "1.07.02", "1.00.02"),
        ("H6181", "1.03.00", "1.00.03"),
        ("H6182", "1.02.16", "1.00.01"),
    ],
)
def test_original_controller_profiles_restore_only_complete_missing_pact(model, firmware, hardware):
    legacy = device_profile(model, None, None, firmware=firmware, hardware=hardware, original_controller=True)
    partial = device_profile(model, 1, None, firmware=firmware, hardware=hardware, original_controller=True)

    assert legacy.supports_rgb
    assert legacy.command_operation_supported("brightness")
    assert legacy.command_operations != frozenset({"power"})
    assert partial.command_operations == frozenset({"power"})
    assert not partial.supports_rgb

    assert not device_profile(
        "H6199", None, None, firmware=firmware, hardware=hardware, original_controller=True
    ).supports_rgb


@pytest.mark.parametrize("model", ["H60B0", "H612A", "H7029"])
def test_existing_pact_bootstraps_keep_shared_basic_controls(model):
    profile = device_profile(model, None, None)

    assert profile.command_operations == frozenset({"power", "brightness"})
    assert profile.can_read(ReadDomain.BRIGHTNESS)


@pytest.mark.parametrize(
    ("model", "pact"),
    [
        ("H6138", (1, 1)),
        ("H6139", (1, 1)),
        ("H6159", (1, 1)),
        ("H6181", (1, 1)),
        ("H6182", (1, 1)),
        ("H6199", (1, 1)),
        ("H6138", (10, 1)),
        ("H6139", (10, 1)),
        ("H6159", (2, 1)),
        ("H6181", (10, 1)),
        ("H6182", (2, 1)),
        ("H6199", (2, 1)),
    ],
)
def test_pact_revision_families_keep_explicit_legacy_and_modern_routes(model, pact):
    profile = device_profile(model, *pact, firmware="1.03.00", hardware="1.00.03")

    assert profile.requires_qualified_identity
    assert profile.requires_pact_confirmation
    assert profile.confirms_pact_from_advertisement is (model == "H6199")
    assert profile.supports_rgb
    assert profile.command_operation_supported("brightness")
    assert profile.command_operation_supported("power")


@pytest.mark.parametrize(
    "invalid",
    [
        {},
        {"requires_pact_confirmation": True, "reconciles_marker_pact": True},
        {"requires_pact_confirmation": True, "read_domains": frozenset({ReadDomain.PACT})},
    ],
)
def test_advertisement_pact_confirmation_requires_an_exclusive_strict_route(invalid):
    capabilities = {
        "requires_qualified_identity": True,
        "profile_pact_dependent": True,
        "confirms_pact_from_advertisement": True,
        **invalid,
    }

    with pytest.raises(ValueError, match="Advertisement Pact confirmation"):
        ModelProfile("x", **capabilities)


@pytest.mark.parametrize(("model", "capacity"), [("H1A42", 12), ("H1A43", 20), ("H1AB2", 50)])
def test_product_geometry_capacity_is_shared_with_status_admission(model, capacity):
    profile = get_profile(model)

    assert profile.physical_ic_capacity == capacity
    for count in (1, capacity):
        assert (
            profile_with_physical_ic_count(
                profile, count, segment_count_ceiling=profile.segment_count_capacity or profile.segment_count
            ).physical_ic_count
            == count
        )
    with pytest.raises(ValueError, match="outside product capacity"):
        profile_with_physical_ic_count(
            profile, capacity + 1, segment_count_ceiling=profile.segment_count_capacity or profile.segment_count
        )
    with pytest.raises(ValueError, match="within product capacity"):
        replace(profile, physical_ic_capacity=capacity, physical_ic_count=capacity + 1)


@pytest.mark.parametrize("pact", [(None, None), (1, 2), (2, 2), (3, 1)])
def test_h61e5_unknown_pacts_keep_only_basic_controls(pact):
    profile = device_profile("H61E5", *pact)

    assert profile.basic_controls_only
    assert not profile.supports_rgb
    assert not profile.supports_color_temperature
    assert not profile.supports_segments
    assert not profile.supports_scenes
    assert not profile.supports_music_mode
    assert not profile.effect_workflows


def test_h61f5_prepares_exact_geometry_without_replacing_product_catalogue():
    profile = get_profile("H61F5")

    assert profile.physical_ic_count == 50
    assert profile.scene_catalogue_sku == "H61F5"
    assert profile.scene_command_versions == frozenset({0, 1})
    assert profile.rgbic_scene_v0 is False


def test_h612a_has_exact_supported_product_and_revision_contracts():
    profile = MODEL_PROFILES["H612A"]

    assert profile.support_quality is SupportQuality.SUPPORTED and profile.confirmation_issue == 687
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == (
        "H617A",
        "H612A",
        "H617A",
    )
    assert profile.extended_static_grammar == "H612A" and profile.setting_grammar == "H612A"
    assert (profile.physical_ic_count, profile.segment_count, profile.segment_group_size) == (20, 10, 4)
    assert profile.physical_ic_capacity == 20 and profile.segment_count_ic_divisor == 2
    assert profile.whole_device_mask == 0x3FF and profile.color_temp_range == (2700, 6500)
    assert profile.supports_power_on_behaviour and profile.strip_length_metres == (5,)
    assert profile.scene_catalogue_sku == "H612A" and "H612A" in BLE_DISCOVERABLE_MODELS
    assert model_from_ble_name("Govee_H612A_ABC") == "H612A"
    assert len(profile.music_modes) == 11 and profile.advanced_scene_carrier == (29884, 41599)


@pytest.mark.parametrize("pact", [(1, 1), (1, 2), (2, 1)])
def test_h612a_known_pacts_grant_the_full_profile(pact):
    assert device_profile("H612A", *pact) == MODEL_PROFILES["H612A"]


@pytest.mark.parametrize("pact", [(None, None), (1, 3), (2, 2), (10, 1)])
def test_h612a_unknown_pacts_keep_only_basic_controls(pact):
    profile = device_profile("H612A", *pact)
    assert profile.command_operations == frozenset({"power", "brightness"})
    assert not profile.supports_rgb and not profile.supports_scenes and not profile.music_modes
    assert not profile.supports_power_on_behaviour and profile.can_read(ReadDomain.PACT)


def test_owner_confirmation_issues_are_exact_sku_and_cover_experimental_models():
    issues = {
        model: profile.confirmation_issue
        for model, profile in MODEL_PROFILES.items()
        if profile.confirmation_issue is not None
    }
    assert all(
        profile.confirmation_issue is not None
        for profile in MODEL_PROFILES.values()
        if profile.support_quality is SupportQuality.EXPERIMENTAL
    )
    assert len(set(issues.values())) == len(issues)
    assert all(isinstance(issue, int) and issue > 0 for issue in issues.values())
    assert MODEL_PROFILES["H617E"].confirmation_issue is None
    assert MODEL_PROFILES["H617F"].confirmation_issue is None


@pytest.mark.parametrize("pact", [(1, 1), (2, 1), (2, 2), (None, None), (10, 3)])
def test_h6097_pact_admission_does_not_depend_on_version_query_success(pact):
    profile = device_profile("H6097", *pact)
    known = pact in {(1, 1), (2, 1)}
    assert profile.supports_rgb is known
    assert profile.supports_power_on_behaviour is known
    assert profile.supports_video_mode is known
    assert bool(profile.music_modes) is known
    assert profile.can_read(ReadDomain.POWER) and profile.can_read(ReadDomain.BRIGHTNESS)
    if known:
        assert profile == MODEL_PROFILES["H6097"]
        assert profile.physical_ic_count == 24 and profile.segment_count == 14
        assert not profile.video_firmware_conditions
    else:
        assert profile.command_operations == {"power", "brightness"}
        assert not profile.supports_custom_effects and not profile.supports_scenes
        assert not profile.dreamview_operations and not profile.supports_white_balance


@pytest.mark.parametrize(
    ("pact", "firmware", "hardware", "wire_range"),
    [
        ((1, 2), "1.07.00", "1.00.03", (6, 254)),
        ((1, 1), "1.07.01", "1.00.04", (20, 254)),
        ((1, 2), "1.07.01", "1.00.04", (20, 254)),
        ((1, 2), "1.08.00", "1.01.00", (20, 254)),
        ((1, 2), "1.06.99", "1.00.04", (20, 254)),
        ((1, 2), "1.07.00", "1.00.02", (6, 254)),
        ((1, 2), "1.07.00", "2.00.04", None),
        ((1, 2), "1.07.00", "1.04", None),
        ((1, 2), "1.07", "1.00.04", None),
        ((1, 2), None, "1.00.04", None),
        ((1, 2), "1.07.00", None, None),
        ((1, 3), "1.07.01", "1.00.04", None),
        ((10, 2), "3.01.00", "1.00.04", None),
        ((None, None), "1.07.00", "1.00.04", None),
    ],
)
def test_h6125_pact1_register_and_invalid_identity_gates(pact, firmware, hardware, wire_range):
    profile = device_profile("H6125", *pact, firmware=firmware, hardware=hardware)

    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.confirmation_issue == MODEL_PROFILES["H6125"].confirmation_issue
    if wire_range is None:
        assert profile is const.H6125_POWER_ONLY_PROFILE
        assert profile.command_operations == frozenset({"power"}) and profile.outbound_transform is None
        assert profile.read_domains == {ReadDomain.POWER, ReadDomain.FIRMWARE, ReadDomain.HARDWARE}
    else:
        assert profile.name == MODEL_PROFILES["H6125"].name
        assert profile.brightness_wire_range == wire_range
        assert profile.outbound_transform is not None
        # The cached transform keeps profile equality stable, so refreshes do not reset state.
        assert profile == device_profile("H6125", *pact, firmware=firmware, hardware=hardware)


@pytest.mark.parametrize(
    ("pact", "firmware", "hardware", "music_count", "colour_temperature", "groups"),
    [
        ((1, 1), "1.00.11", "1.00.01", 4, False, 4),
        ((1, 1), "1.04.08", "1.00.04", 4, False, 4),
        ((1, 2), "1.05.99", "1.00.03", 4, False, 4),
        ((1, 2), "1.06.00", "1.00.03", 4, True, 5),
        ((1, 2), "1.07.00", "1.00.03", 11, True, 5),
        ((10, 1), "2.03.99", "2.01.01", 4, True, 5),
        ((10, 1), "2.04.00", "2.01.01", 11, True, 5),
        ((10, 2), "3.00.99", "3.01.10", 4, True, 5),
        ((10, 2), "3.01.00", "3.01.10", 11, True, 5),
        ((10, 2), "3.04.37", "3.01.10", 11, True, 5),
        ((10, 3), "3.04.37", "3.01.10", 11, True, 5),
    ],
)
def test_h6125_colour_and_music_have_independent_revision_gates(
    pact, firmware, hardware, music_count, colour_temperature, groups
):
    profile = device_profile("H6125", *pact, firmware=firmware, hardware=hardware)
    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.supports_rgb
    assert profile.supports_color_temperature is colour_temperature
    assert profile.segment_group_count == groups
    assert len(profile.music_modes) == music_count
    if pact[0] == 10:
        assert profile.outbound_transform is None and profile.brightness_wire_range is None
        assert profile.a1_diy_selector is None


@pytest.mark.parametrize("hardware", ["2.02.01", "3.04.10"])
def test_h6125_unmapped_hardware_does_not_inherit_the_modern_route(hardware):
    profile = device_profile("H6125", 10, 2, firmware=f"{hardware[0]}.04.37", hardware=hardware)
    assert profile is const.H6125_POWER_ONLY_PROFILE


@pytest.mark.parametrize(
    ("pact", "firmware", "hardware", "kelvin", "music_count", "scene_versions"),
    [
        ((1, 1), "1.05.01", "1.00.01", False, 4, {0}),
        ((1, 2), "1.06.00", "1.00.02", False, 4, {0, 1}),
        ((1, 2), "1.05.99", "1.00.03", False, 4, {0}),
        ((1, 2), "1.06.00", "1.00.03", True, 4, {0, 1}),
        ((1, 2), "1.07.00", "1.00.01", False, 11, {0}),
        ((10, 1), "2.03.99", "2.01.01", True, 4, {0, 1}),
        ((10, 1), "2.04.00", "2.01.01", True, 11, {0, 1}),
        ((10, 2), "3.00.99", "3.01.01", True, 4, {0, 1}),
        ((10, 2), "3.01.00", "3.01.01", True, 11, {0, 1}),
    ],
)
def test_strip_colour_music_and_scene_requirements_resolve_independently(
    pact, firmware, hardware, kelvin, music_count, scene_versions
):
    profile = device_profile("H6127", *pact, firmware=firmware, hardware=hardware)
    assert profile.supports_color_temperature is kelvin
    assert profile.supports_segment_color_temperature is kelvin
    assert len(profile.music_modes) == music_count
    assert profile.scene_command_versions == scene_versions
    assert profile.rgbic_scene_v0 is (pact[0] == 1 and not kelvin)
    assert profile == device_profile("H6127", *pact, firmware=firmware, hardware=hardware)


def test_register_range_requires_the_transform_that_encodes_it():
    with pytest.raises(ValueError, match="requires the outbound transform"):
        ModelProfile("x", brightness_wire_range=(20, 254))
    with pytest.raises(ValueError, match="register range"):
        ModelProfile("x", brightness_wire_range=(0, 254), outbound_transform=lambda packet: packet)


@pytest.mark.parametrize(
    "bounds", [None, (9000, 2000), (2000, 2000), (999, 6500), (2000, 10001), (2050, 6500), (True, 6500)]
)
def test_colour_temperature_requires_explicit_valid_kelvin_bounds(bounds):
    with pytest.raises(ValueError, match="Kelvin range"):
        ModelProfile("Synthetic temperature light", supports_color_temperature=True, color_temp_range=bounds)


@pytest.mark.parametrize(
    ("segment_temperature", "sources"),
    [
        (True, ()),
        (False, (const.LightSource("pole", "pole_enabled", (), color_modes=frozenset({"color_temp"})),)),
    ],
)
def test_non_main_temperature_controls_also_require_explicit_kelvin_bounds(segment_temperature, sources):
    capabilities = {
        "supports_segment_color_temperature": segment_temperature,
        "light_sources": sources,
        "boolean_controls": frozenset({"pole_enabled"}) if sources else frozenset(),
        "command_grammar": "H607C",
        "status_grammar": "H607C",
    }
    with pytest.raises(ValueError, match="explicit Kelvin range"):
        ModelProfile("Synthetic source temperature light", **capabilities)
    profile = ModelProfile("Synthetic source temperature light", color_temp_range=(2200, 6500), **capabilities)
    assert not profile.supports_color_temperature


def test_h7020_candidate_is_qualified_by_pact_not_guessed_firmware():
    profile = MODEL_PROFILES["H7020"]
    assert profile.support_quality is SupportQuality.SUPPORTED
    assert "H7020" in BLE_DISCOVERABLE_MODELS
    assert profile.command_grammar == profile.status_grammar == "H7020"
    assert profile.effect_grammar == "H617A"
    assert profile.setup_required_read_domains == {ReadDomain.POWER}
    assert profile.brightness_wire_range is None and profile.outbound_transform is None
    assert profile.supports_rgb and profile.supports_color_temperature
    assert (profile.min_color_temp_kelvin, profile.max_color_temp_kelvin) == (2300, 6700)
    for pact in (1, 2):
        assert device_profile("H7020", pact, 1) is profile
    for pact, code in ((None, None), (1, 2), (2, 2), (3, 1)):
        unknown = device_profile("H7020", pact, code)
        assert unknown.command_operations == {"power", "brightness"}
        assert not unknown.supports_segments and not unknown.supports_music_mode
        assert not unknown.boolean_controls and not unknown.configured_string_counts
    assert device_profile("H6046", 2, 2).command_operations == {"power", "brightness"}


def test_h7029_uses_exact_pact_and_explicit_bulb_geometry():
    profile = MODEL_PROFILES["H7029"]
    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.confirmation_issue == 777
    assert device_profile("H7029", 1, 1) is profile
    assert profile.command_grammar == profile.status_grammar == "H7020"
    assert profile.effect_grammar == "H617A"
    assert profile.configured_string_counts == (8, 16, 23, 24)
    assert (profile.segment_count, profile.segment_count_capacity) == (8, 24)
    assert (profile.min_color_temp_kelvin, profile.max_color_temp_kelvin) == (2000, 9000)
    assert profile.bulbs_per_string == 1
    assert profile.profile_pact_dependent and profile.requires_qualified_identity
    assert not profile.requires_pact_confirmation and not profile.reconciles_marker_pact
    assert profile.configured_geometry_translation_key == "configured_bulbs"
    assert not profile.supports_music_mode and "music" not in profile.command_operations
    for pact, code in ((None, None), (1, 2), (2, 1), (2, 2), (3, 1)):
        unknown = device_profile("H7029", pact, code)
        assert unknown.command_operations == {"power", "brightness"}
        assert not unknown.configured_string_counts and not unknown.supports_segments


def test_h70c2_uses_exact_catalogue_with_rgbic_geometry():
    profile = MODEL_PROFILES["H70C2"]

    assert profile.support_quality is SupportQuality.EXPERIMENTAL
    assert profile.confirmation_issue == 795
    assert "H70C2" in BLE_DISCOVERABLE_MODELS
    assert profile.protocol_identity == profile.command_grammar == profile.status_grammar == "H617A"
    assert profile.effect_grammar == "H617A"
    assert profile.scene_catalogue_sku == "H70C2"
    assert profile.scene_command_versions == {0, 1}
    assert profile.rgbic_scene_v0 is False
    assert profile.physical_ic_count == 200
    assert profile.segment_count == 15 and profile.segment_group_size == 3
    assert profile.supports_rgb and not profile.supports_color_temperature
    assert profile.supports_segment_writes and profile.supports_segment_brightness
    assert not profile.supports_segment_color_temperature
    assert profile.supports_scenes and profile.supports_custom_effects and profile.supports_music_mode


def test_h6076_profile_is_basic_and_fail_closed_until_identity_qualifies_music():
    profile = device_profile("H6076", None, None)
    assert profile == const._H6076_PROFILE
    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.state_readable
    assert profile.read_domains == {
        ReadDomain.POWER,
        ReadDomain.BRIGHTNESS,
        ReadDomain.COLOUR_MODE,
        ReadDomain.FIRMWARE,
        ReadDomain.HARDWARE,
        ReadDomain.SEGMENTS,
    }
    assert profile.setup_required_read_domains == {ReadDomain.POWER, ReadDomain.BRIGHTNESS}
    assert profile.supports_rgb and profile.supports_color_temperature
    assert (profile.min_color_temp_kelvin, profile.max_color_temp_kelvin) == (2700, 6500)
    assert profile.supports_color_mode_readback
    assert (
        profile.supports_custom_effects and profile.supports_advanced_effects and profile.supports_multi_layered_effects
    )
    assert profile.supports_scenes
    assert profile.supports_music_mode
    assert profile.music_modes == ("energetic", "rhythm", "bounce", "hopping", "beat", "spray")
    assert profile.readback_music_modes == const._H6076_ALL_MUSIC_MODES
    assert profile.supports_segments and profile.supports_segment_brightness
    assert not profile.supports_segment_color_temperature
    assert (profile.segment_count, profile.segment_group_size, profile.physical_ic_count) == (7, 4, 14)
    assert profile.whole_device_mask == 0x007F
    assert (profile.command_grammar, profile.status_grammar, profile.effect_grammar) == ("H617A", "H6076", "H617A")
    assert protocol_model("H6076") == "H6076"
    assert profile.boolean_controls == frozenset({"gradual"})


@pytest.mark.parametrize("model", ["H60B0", "H6046", "H607C", "H6097", "H7020"])
def test_unknown_revision_cannot_inherit_effect_or_native_control_capabilities(model):
    profile = device_profile(model, None, None)
    assert profile.command_operations == {"power", "brightness"}
    assert not supported_effect_categories(model, profile=profile)
    assert profile.effect_grammar is None and not profile.boolean_controls
    assert profile.light_sources == MODEL_PROFILES[model].light_sources
    assert not profile.supports_advanced_effects and not profile.supports_whole_relative_brightness
    assert not profile.supports_relative_brightness and not profile.supports_music_mode
    assert profile.setup_required_read_domains <= profile.read_domains
    assert profile.requires_pact_confirmation == MODEL_PROFILES[model].requires_pact_confirmation


def test_h6076_registry_profile_is_the_music_ceiling_of_the_basic_profile():
    ceiling = MODEL_PROFILES["H6076"]

    assert ceiling.music_grammar == "H6076"
    assert (
        ceiling.music_upload_before_selector
        and ceiling.music_requires_upload_ack
        and ceiling.music_params_require_activation
    )
    assert [slug for slug in ceiling.music_modes] == [
        "energetic",
        "rhythm",
        "bounce",
        "hopping",
        "beat",
        "spray",
        "skittles",
        "torch",
        "candy_crush",
        "fusion",
        "shiny",
        "separation",
    ]
    assert (
        replace(
            ceiling,
            color_temp_range=(2700, 6500),
            music_modes=("energetic", "rhythm", "bounce", "hopping", "beat", "spray"),
            readback_music_modes=const._H6076_ALL_MUSIC_MODES,
            music_variants=const.H6076_LEGACY_MUSIC_VARIANTS,
            music_upload_before_selector=False,
            music_requires_upload_ack=False,
            music_params_require_activation=False,
        )
        == const._H6076_PROFILE
    )
    assert supported_effect_categories("H6076") == ("scenes", "effects", "multi_layered", "reactive", "advanced")


@pytest.mark.parametrize(
    ("pact", "firmware", "qualified", "min_kelvin"),
    [
        ((1, 1), "1.02.00", True, 2200),
        ((2, 1), "1.04.05", True, 2700),
        ((1, 1), "1.04.08", True, 2200),
        ((1, 1), "1.01.99", False, 2200),
        ((2, 1), "1.01.99", False, 2700),
        ((1, 1), "1.2.0", False, 2200),
        ((1, 1), None, False, 2200),
        ((1, 2), "1.04.05", False, 2700),
        ((3, 1), "1.04.05", False, 2700),
        ((None, None), "1.04.05", False, 2700),
    ],
)
def test_h6076_music_needs_a_known_pact_and_software_1_02_or_newer(pact, firmware, qualified, min_kelvin):
    profile = device_profile("H6076", *pact, firmware=firmware, hardware="3.05.00")

    assert (len(profile.music_modes) == 12) is qualified
    assert (len(profile.music_modes) == 6) is not qualified
    assert profile.min_color_temp_kelvin == min_kelvin


def test_h6102_static_candidate_is_exact_and_discoverable():
    profile = MODEL_PROFILES["H6102"]

    assert profile.support_quality is SupportQuality.SUPPORTED
    assert profile.command_grammar == "H617A"
    assert profile.status_grammar == "H6102"
    assert profile.scene_catalogue_sku == "H6102"
    assert profile.requires_notifications
    assert profile.supports_rgb
    assert BLE_DISCOVERABLE_MODELS == frozenset(MODEL_PROFILES)
    assert model_from_ble_name("Govee_H6102_ABCD") == "H6102"


@pytest.mark.parametrize("pact", [(1, 1), (2, 1), (3, 1)])
def test_h8604_known_pact_profiles_full_experimental_contract(pact):
    profile = device_profile("H8604", *pact)

    assert profile.support_quality is SupportQuality.EXPERIMENTAL
    assert profile.confirmation_issue == 688
    assert profile.supports_rgb and profile.supports_color_temperature
    assert (profile.physical_ic_count, profile.segment_count) == (90, 14)
    assert profile.color_temp_range == KELVIN_RANGE_2000_9000
    assert profile.music_grammar == "H8604" and profile.music_modes == ("energetic", "rhythm", "spectrum", "rolling")
    assert profile.video_modes == ("movie",) and profile.dreamview_max_sub_devices == 10
    assert profile.supports_video_sensitivity and profile.hdmi_input_count == 4
    assert profile.supports_video_color_calibration
    assert profile.static_readback_gradual
    assert profile.supports_hdmi_box_light
    assert profile.boolean_controls == {"gradual"}
    assert profile.scene_catalogue_sku == "H8604"
    assert profile.supports_power_on_behaviour and "gradual" in profile.boolean_controls


def test_h8604_unknown_pact_fails_closed_to_basic_controls():
    profile = device_profile("H8604", 4, 1)

    assert profile.basic_controls_only
    assert not profile.supports_rgb and not profile.supports_video_mode and not profile.dreamview_operations


def test_h6179_profile_uses_exact_experimental_capabilities():
    profile = MODEL_PROFILES["H6179"]

    assert profile.support_quality is SupportQuality.EXPERIMENTAL
    assert profile.read_domains == {
        ReadDomain.POWER,
        ReadDomain.BRIGHTNESS,
        ReadDomain.MODE,
        ReadDomain.FIRMWARE,
        ReadDomain.HARDWARE,
    }
    assert profile.setup_required_read_domains == {
        ReadDomain.POWER,
        ReadDomain.BRIGHTNESS,
        ReadDomain.MODE,
    }
    assert profile.supports_rgb and profile.supports_color_temperature
    assert profile.supports_scenes and profile.scene_catalogue_sku == "H6179"
    assert profile.supports_custom_effects and profile.supports_multi_layered_effects
    assert profile.music_modes == ("mode_0", "mode_1")
    assert profile.selector_only_scene_bits == 8
    assert profile.command_grammar == profile.status_grammar == profile.effect_grammar == "H6179"
    assert protocol_model("H6179") == "H6179"


def test_setup_required_domains_must_be_readable():
    with pytest.raises(ValueError, match="setup-required"):
        ModelProfile("x", setup_required_read_domains=frozenset({ReadDomain.POWER}))
    with pytest.raises(ValueError, match="selector-only scene width"):
        ModelProfile("x", selector_only_scene_bits=17)


@pytest.mark.parametrize("domain", list(ReadDomain))
def test_read_domains_require_status_grammar(domain):
    with pytest.raises(ValueError, match="read domains require a status grammar"):
        ModelProfile("x", command_grammar="H6199", status_grammar=None, read_domains=frozenset({domain}))


@pytest.mark.parametrize(
    "domain",
    [
        ReadDomain.POWER,
        ReadDomain.BRIGHTNESS,
        ReadDomain.COLOUR_MODE,
        ReadDomain.MODE,
        ReadDomain.FIRMWARE,
        ReadDomain.HARDWARE,
        ReadDomain.SEGMENTS,
    ],
)
def test_basic_read_domains_require_command_grammar(domain):
    with pytest.raises(ValueError, match="basic read domains require a command grammar"):
        ModelProfile("x", command_grammar=None, status_grammar="H6199", read_domains=frozenset({domain}))


@pytest.mark.parametrize(
    "domain",
    [
        ReadDomain.SUBORDINATE_20,
        ReadDomain.SUBORDINATE_21,
        ReadDomain.DISPLAY_SETTING,
        ReadDomain.RELATIVE_BRIGHTNESS,
        ReadDomain.OTHER,
    ],
)
def test_non_basic_read_domains_do_not_require_command_grammar(domain):
    profile = ModelProfile("x", command_grammar=None, status_grammar="H6199", read_domains=frozenset({domain}))
    assert profile.can_read(domain)


def test_unknown_models_fail_closed():
    assert get_profile("nope") is UNSUPPORTED_PROFILE
    assert not UNSUPPORTED_PROFILE.supports_segments
    assert not UNSUPPORTED_PROFILE.supports_music_mode
    assert resolve_model("H617A-extra") is None
    assert resolve_model("H9999") is None
    assert get_profile("H9999").command_grammar is None
    assert get_profile("H9999").status_grammar is None
    assert UNSUPPORTED_PROFILE.effect_grammar is None


def test_effect_family_defaults_and_options():
    assert default_effect_families("H617A") == {"scenes", "music"}
    assert default_effect_families("H6199") == {"video"}
    assert default_effect_families("H8604") == {"scenes", "music", "video"}
    assert effect_families_from_options("H6199", {}) == {"video"}
    assert effect_families_from_options(
        "H6199",
        {CONF_EFFECT_FAMILIES: ["scenes", "music", "unsupported"]},
    ) == {"scenes", "music"}
    assert prefix_effect_names_from_options({}) is False
    assert prefix_effect_names_from_options({CONF_PREFIX_EFFECT_NAMES: True}) is True
    assert prefix_effect_names_from_options({CONF_PREFIX_EFFECT_NAMES: 1}) is False
    assert always_include_custom_effects_from_options({}) is False
    assert always_include_custom_effects_from_options({CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: True}) is True
    assert always_include_custom_effects_from_options({CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS: 1}) is False


def test_model_specific_music_capabilities():
    assert MODEL_PROFILES["H617A"].music_modes == (
        "energetic",
        "rhythm",
        "spectrum",
        "rolling",
        "separation",
        "hopping",
        "piano_keys",
        "fountain",
        "day_and_night",
        "bloom",
        "shiny",
    )
    assert MODEL_PROFILES["H6199"].music_modes == ("energetic", "rhythm", "spectrum", "rolling")
    assert MODEL_PROFILES["H617E"].music_modes == MODEL_PROFILES["H617A"].music_modes
    assert MODEL_PROFILES["H6199"].effect_grammar == "H6199"
    assert MODEL_PROFILES["H6199"].video_grammar == "H6199"
    assert MODEL_PROFILES["H6199"].video_modes == ("movie", "game")
    assert MODEL_PROFILES["H6199"].supports_video_capture_region
    assert MODEL_PROFILES["H6199"].supports_video_saturation
    assert MODEL_PROFILES["H617A"].supports_music_color
    assert MODEL_PROFILES["H6199"].supports_music_color
    assert (MODEL_PROFILES["H617A"].music_sensitivity_min, MODEL_PROFILES["H617A"].music_sensitivity_max) == (0, 99)
    assert (MODEL_PROFILES["H6199"].music_sensitivity_min, MODEL_PROFILES["H6199"].music_sensitivity_max) == (0, 100)
    assert not MODEL_PROFILES["H6199"].supports_white_brightness
    assert not MODEL_PROFILES["H6199"].static_readback_echoes_color
    assert MODEL_PROFILES["H6199"].supports_video_sound_effects


async def test_new_encoding_metadata_does_not_enable_music_before_profile_construction(monkeypatch):
    # Inject after the registry assignment, before profiles are built, in an isolated module.
    tree = ast.parse(Path(const.__file__).read_text())
    assignment = next(
        node
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "MUSIC_MODE_SLUGS"
    )
    tree.body.insert(tree.body.index(assignment) + 1, ast.parse('MUSIC_MODE_SLUGS["future_mode"] = 5').body[0])
    namespace = ModuleType("_music_profile_regression")
    namespace.__package__ = const.__package__
    monkeypatch.setitem(sys.modules, namespace.__name__, namespace)
    exec(compile(ast.fix_missing_locations(tree), const.__file__, "exec"), namespace.__dict__)  # noqa: S102
    monkeypatch.setitem(const.MUSIC_MODE_SLUGS, "future_mode", 5)

    for model in ("H617A", "H617C", "H617E", "H6199"):
        profile = namespace.MODEL_PROFILES[model]
        assert profile.music_modes == MODEL_PROFILES[model].music_modes
        assert "future_mode" not in profile.music_modes
        monkeypatch.setitem(MODEL_PROFILES, model, profile)
        assert "future_mode" not in {mode.id for mode in effect_catalogue._native_music_modes(model)}
        with pytest.raises(ValueError, match="does not support music mode"):
            music_code_for(model, "future_mode", profile=profile)
        assert music_slug_for(model, 5, profile=profile) == "energetic"
        entries = effect_selector_entries(
            model, frozenset({const.EFFECT_CATEGORY_REACTIVE}), (), prefix_effect_names=False
        )
        assert {entry.value for entry in entries} == set(profile.music_modes)
        item = LibraryItem.new("Unenabled", MusicProfile(model, "future_mode", 50))
        assert compatibility(item, model).state is CompatibilityState.INCOMPATIBLE
        with pytest.raises(ValueError, match="does not support music mode"):
            compile_music_profile(item, model)
        coordinator = GoveeBLECoordinator.__new__(GoveeBLECoordinator)
        coordinator.model = model
        coordinator.profile = profile
        coordinator.send_command = AsyncMock()
        with pytest.raises(ValueError, match="music mode"):
            await coordinator.async_select_music_slug("future_mode")
        coordinator.send_command.assert_not_awaited()


def test_every_colour_temperature_range_lies_on_the_kelvin_table_grid() -> None:
    """Bounds off the 100 K grid or outside the table would make companion colours silently black."""
    for model in MODEL_PROFILES:
        for pact, hardware, firmware in itertools.product(
            [(None, None), (1, 1), (1, 3), (2, 1), (4, 1), (10, 1), (10, 2)],
            [None, "1.00.00", "1.04.03", "3.01.00"],
            [None, "1.00.00", "1.02.00", "2.03.00"],
        ):
            profile = device_profile(model, *pact, firmware=firmware, hardware=hardware)
            if profile.color_temp_range is None:
                assert not profile.supports_color_temperature, model
                continue
            low, high = profile.color_temp_range
            assert 1000 <= low <= high <= 10000 and low % const.KELVIN_STEP == high % const.KELVIN_STEP == 0, model


def test_whole_device_mask_follows_segment_count_unless_overridden():
    profile = MODEL_PROFILES["H617A"]
    assert replace(profile, segment_count=5).whole_device_mask == 0b11111
    assert MODEL_PROFILES["H600A"].whole_device_mask == 1
    assert replace(MODEL_PROFILES["H600A"], segment_count=3).whole_device_mask == 1
