"""Model checks the type system cannot express; run over every model by test_models.py."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import MISSING, fields
from itertools import combinations
from pathlib import Path
from typing import Any

from custom_components.ha_govee_led_ble.const import FAMILY_CATEGORIES
from custom_components.ha_govee_led_ble.effects.compiler import compile_content, content_route
from custom_components.ha_govee_led_ble.effects.content import (
    MUSIC_KIND,
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
    EffectError,
)
from custom_components.ha_govee_led_ble.models.authoring import music_template, video_template
from custom_components.ha_govee_led_ble.models.catalogue import SceneType, scenes
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    COLOUR_SEGMENTS,
    CONTROL_SPECS,
    IDENTITY_READS,
    STANDARD_MUSIC_MODES,
    VERSION_READS,
    Capability,
    Control,
    EffectKind,
    IdentityValue,
    Model,
    NumberSpec,
    Read,
    Register,
    SelectSpec,
    SensorSpec,
    SwitchSpec,
    Transfer,
    VideoSetting,
    facet,
    outcomes,
    required,
)
from custom_components.ha_govee_led_ble.protocol.frame import schema_root
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.studio.projection import templates

_SEGMENT_CAPABILITIES = {
    Capability.SEGMENT_RGB,
    Capability.SEGMENT_BRIGHTNESS,
    Capability.SEGMENT_COLOUR_TEMP,
}
_INTEGRATION = Path(__file__).parents[2] / "custom_components/ha_govee_led_ble"
_STRINGS = _INTEGRATION / "strings.json"
_TRANSLATIONS = _INTEGRATION / "translations/en.json"


def check(model: Model) -> list[str]:
    errors: list[str] = []
    root = None
    try:
        root = schema_root(model.schema)
        errors += [
            f"schema has no {name} type" for name in ("Write", "Notify", "UploadBody") if not hasattr(root, name)
        ]
    except (ImportError, AttributeError) as error:
        errors.append(
            f"schema {model.schema} is not generated ({error}): add models/{model.folder}/{model.schema}.ksy,"
            " then run make protocol"
        )

    if not model.protocol_ids:
        errors.append("no supported protocol IDs")
    if model.experimental and model.confirmation_issue is None:
        errors.append("an experimental model needs a confirmation issue")
    if not model.experimental and model.confirmation_issue is not None:
        errors.append("only an experimental model carries a confirmation issue")
    for outcome in outcomes(model):  # authored native content travels as its family's route says
        if root is not None:
            for condition, name in (
                (Transfer.A4 in outcome.transfers, "A4UploadBody"),
                (Transfer.A1 in outcome.transfers, "A1UploadBody"),
                (bool(outcome.status.bulk), "BulkPayload"),
            ):
                message = f"schema has no {name} type"
                if condition and not hasattr(root, name) and message not in errors:
                    errors.append(message)
        for family_id, family in outcome.native_families.items():
            route = outcome.effects.get(family.body)
            if route is not None and route.transfer is not family.transfer:
                errors.append(f"native family {family_id} travels in {family.transfer}, its authored route in another")
    # One rule per reference check: each facet it gives comes from it alone, varies with the check, and keeps its
    # default on the model. A required setting has none: identity is read with the model's own value, so that is one of
    # the rule's outcomes.
    paths = [path for rule in model.rules for path in rule.otherwise]
    errors += [
        f"{first} and {second} overlap: give each facet from one rule"
        for first, second in combinations(paths, 2)
        if f"{first}.".startswith(f"{second}.") or f"{second}.".startswith(f"{first}.")
    ]
    for rule in model.rules:
        given = [rule.otherwise, *(case.then for case in rule.cases)]
        if not rule.mirrors.strip():
            errors.append("every rule names the reference check it copies")
        if not rule.otherwise or any(then.keys() != rule.otherwise.keys() for then in given):
            errors.append(f"rule {rule.mirrors!r}: every case must give the same facets")
            continue
        for path in rule.otherwise:
            try:
                value = facet(model, path)
            except AttributeError, TypeError, ValueError:
                errors.append(f"{path} is not a model setting")
                continue
            if path.partition(".")[0] == "pacing":  # identity is read with the model's own pacing, before any rule
                errors.append(f"rule {rule.mirrors!r}: pacing cannot depend on identity")
            if not _unset(model, path, value, [then[path] for then in given]):
                errors.append(f"{path} is set on the model and by a rule: leave it at its default on the model")
            if _told_apart(given, [path]) < 2:
                errors.append(f"rule {rule.mirrors!r} gives {path} the same in every case")
        if _welded(given):
            errors.append(f"rule {rule.mirrors!r} copies two checks: its facets change independently")
    if errors:
        return errors
    errors += [
        f"rule {rule.mirrors!r} has a case no identity reaches"
        for rule in model.rules
        for then in (*(case.then for case in rule.cases), rule.otherwise)
        if not any(all(facet(m, path) == value for path, value in then.items()) for m in outcomes(model))
    ]
    errors += _control_translations()
    # Every identity a lamp can have must make a whole model.
    for resolved in outcomes(model):
        errors += [error for error in _settings(resolved) if error not in errors]
    return errors


def _control_translations() -> list[str]:
    """Every Control in vocab must have matching entity and option keys in strings.json and translations/en.json."""
    errors: list[str] = []
    for label, path in (("strings.json", _STRINGS), ("translations/en.json", _TRANSLATIONS)):
        entity = json.loads(path.read_text(encoding="utf-8"))["entity"]
        for control in Control:
            spec = CONTROL_SPECS[control]
            platform = (
                "switch"
                if isinstance(spec, SwitchSpec)
                else "select"
                if isinstance(spec, SelectSpec)
                else "number"
                if isinstance(spec, NumberSpec)
                else "sensor"
            )
            entry = entity.get(platform, {}).get(control.value)
            if not isinstance(entry, dict):
                errors.append(f"add {platform}.{control.value} to {label}")
                continue
            expected = (
                {name for name, _ in spec.options}
                if isinstance(spec, SelectSpec)
                else set(spec.options)
                if isinstance(spec, SensorSpec)
                else None
            )
            if expected is not None and set(entry.get("state", {})) != expected:
                errors.append(f"{platform}.{control.value} state keys in {label} must match {sorted(expected)}")
    return errors


def _unset(model: Model, path: str, value: object, given: list[Any]) -> bool:
    """Whether the model leaves a facet to its rule: a set member or mapping key left out, a field at its default, or
    one without a default holding one of the rule's outcomes."""
    owner_path, _, name = path.rpartition(".")
    owner = facet(model, owner_path) if owner_path else model
    if isinstance(owner, frozenset | Mapping):
        return value in (False, None)
    found = next(f for f in fields(owner) if f.name == name)
    default = found.default if found.default_factory is MISSING else found.default_factory()
    return value in given if default is MISSING else value == default


def _told_apart(given: list[Mapping[str, Any]], paths: Iterable[str]) -> int:
    """How many of a rule's outcomes these facets tell apart."""
    found: list[tuple[Any, ...]] = []
    for then in given:
        if (values := tuple(then[path] for path in paths)) not in found:
            found.append(values)
    return len(found)


def _welded(given: list[Mapping[str, Any]]) -> bool:
    """Two checks in one rule: its facets split into two groups that each tell fewer of its outcomes apart."""
    paths = list(given[0])
    whole = _told_apart(given, paths)
    return any(
        _told_apart(given, group) < whole and _told_apart(given, set(paths) - set(group)) < whole
        for size in range(1, len(paths))
        for group in combinations(paths, size)
    )


def _templates(model: Model) -> list[str]:
    errors: list[str] = []
    for template_id, content in _authored(model).items():
        route = content_route(model, content)
        code = None
        if route is not None and not (content.get("kind") == "layered" and content.get("preset_id") is not None):
            code = route.fixed_code if route.fixed_code is not None else route.default_code
            if route.destination_range is not None:
                code = route.destination_range[0]
            if code is None:
                code = 0
        try:
            compiled = compile_content(model, content, diy_code=code)
            cap = intents.capability(compiled.intent) or intents.effect_kind(compiled.intent)
            if cap is None or isinstance(cap, EffectKind) or cap in model.capabilities:
                for step in intents.steps(model, compiled.intent, lambda _key: None):
                    intents.frames(model, step)
        except (EffectError, KeyError, TypeError, ValueError) as error:
            errors.append(f"template {template_id} does not compile: {error}")
    errors += _music_parameters(model)
    return errors


def _authored(model: Model) -> dict[str, dict[str, Any]]:
    authored = dict(templates(model))
    if model.paint is not None and EffectKind.PAINTED in model.effects:
        capacity = model.lights if model.paint.addressing == "lights" else model.commands.segments
        if capacity is not None:
            authored["painted"] = {
                "kind": PAINTED_KIND,
                "effect": model.paint.default_style,
                "speed": model.paint.default_speed,
                "brightness": model.paint.default_brightness,
                "segments": [None] * capacity,
            }
    if model.palette is not None and EffectKind.PALETTE in model.effects:
        family = model.palette.families[0]
        style = family.substyles[0]
        palette = [list(colour) for colour in model.palette.default_colours[: family.palette_max]]
        authored["palette"] = {
            "kind": PALETTE_KIND,
            "family": family.code,
            "variant": style.code,
            "speed": model.palette.basic_speed_min,
            "palette": palette,
        }
        if EffectKind.PALETTE_COMBINED in model.effects:
            authored["palette_combined"] = {
                "kind": PALETTE_COMBINED_KIND,
                "effects": [{"family": family.code, "variant": style.code}],
                "speed": model.palette.combined_speed_min,
                "palette": palette,
            }
    if Capability.MUSIC in model.capabilities and model.music is not None:
        for mode in model.music.modes:
            authored[f"music:{mode.slug}"] = music_template(model, mode.slug)
    if Capability.VIDEO in model.capabilities and model.video is not None:
        for video_mode in model.video.modes:
            authored[f"video:{video_mode.slug}"] = video_template(model, video_mode.slug)
    return authored


def _music_parameters(model: Model) -> list[str]:
    errors: list[str] = []
    if model.music is not None:
        for mode in model.music.modes:
            for name, spec in mode.parameters.items():
                values: list[object] = [spec.default]
                if spec.kind == "number":
                    values += [spec.minimum, spec.maximum]
                elif spec.kind == "switch":
                    values += [False, True]
                elif spec.kind == "select":
                    values += list(spec.options)
                elif spec.allow_none:
                    values.append(None)
                for value in values:
                    content = music_template(model, mode.slug)
                    content["kind"] = MUSIC_KIND
                    content["parameters"][name] = value
                    try:
                        compiled = compile_content(model, content)
                        if Capability.MUSIC in model.capabilities:
                            for step in intents.steps(model, compiled.intent, lambda _key: None):
                                intents.frames(model, step)
                    except (EffectError, KeyError, TypeError, ValueError) as error:
                        errors.append(f"music {mode.slug} parameter {name}={value!r} does not compile: {error}")
    return errors


def _video(model: Model, settings: frozenset[VideoSetting]) -> list[str]:
    """What a video setting needs from the model, and Studio's controls agreeing with it."""
    video = model.video
    if video is None:
        return []
    errors = []
    if VideoSetting.WHITE_BALANCE in settings and not video.white_balance:
        errors.append("white balance needs its positions")
    if VideoSetting.RELATIVE_BRIGHTNESS in settings and not video.brightness_zones:
        errors.append("relative brightness needs its brightness zones")
    if VideoSetting.BLANK_SCREEN in settings and video.blank_screen is None:
        errors.append("blank screen needs a default policy")
    return errors


def _controls(model: Model) -> list[str]:
    errors: list[str] = []
    seen_registers: dict[Register, Control] = {}
    for control in Control:
        if control in model.controls and isinstance(spec := CONTROL_SPECS[control], SwitchSpec | SelectSpec):
            if (other := seen_registers.get(spec.register)) is not None:
                errors.append(f"controls {other.value} and {control.value} both bind register {spec.register.value}")
            seen_registers[spec.register] = control
    if Register.GRADUAL in model.registers and Read.GRADUAL not in model.status.bulk:
        write_op = model.commands.writers.gradual(0)[1]
        query_op = model.status.queries.gradual()[1]
        if write_op != query_op:
            errors.append(f"gradual write opcode 0x{write_op:02x} does not match gradual query opcode 0x{query_op:02x}")
    if Control.LIGHT_COUNT in model.controls and (
        model.segment_layout is None or not isinstance(model.light_capacity, int) or model.light_capacity < 1
    ):
        errors.append("light count control needs a segment layout and a positive factory light count")
    return errors


def _settings(model: Model) -> list[str]:
    errors: list[str] = []
    # Checked within this identity: a capability and the read confirming it may come with the same rule.
    given = model.capabilities | model.effects.keys()
    errors += [f"{cap} has no confirmation evidence: add it to confirm" for cap in given - set(model.confirm)]
    errors += [
        f"{cap} is confirmed by {read}, which this identity does not read"
        for cap in given
        if (read := model.evidence(cap)) not in (ACK, None) and read not in model.reads
    ]
    # An acknowledgement or a colour-mode echo does not show what each segment renders, where the pages can be read.
    if (
        Read.SEGMENTS in model.reads
        and model.confirm.get(Capability.SEGMENT_COLOUR_TEMP, Read.SEGMENTS) != Read.SEGMENTS
    ):
        errors.append("segment colour temperature must be confirmed by segment pages")
    # What a lamp is put back to is what it reports: one that writes a value it never reads can never be put back.
    if (
        model.restorable
        and Capability.SEGMENT_BRIGHTNESS in model.capabilities
        and model.status.queries.segments is COLOUR_SEGMENTS
    ):
        errors.append("segment brightness is written, but the segment pages this identity reads carry colour only")
    errors += _controls(model)

    cmd = model.commands
    try:
        on_table = cmd.kelvin.low < cmd.kelvin.high and all(
            cmd.kelvin(k)[0] == k for k in (cmd.kelvin.low, cmd.kelvin.high)
        )
    except KeyError:
        on_table = False
    if not on_table:
        errors.append("Kelvin range must lie on the companion table")
    if _SEGMENT_CAPABILITIES & model.capabilities and cmd.segments < 1:
        errors.append("segment capabilities need segments")
    if model.status.mode_colour and (
        cmd.segments != 1 or model.segment_layout is not None or not {Read.COLOUR_MODE, Read.BULK_STATUS} & model.reads
    ):
        errors.append("colour from the mode reply needs a one-segment lamp that reads its mode")
    if Read.SEGMENTS in model.status.reads and (model.status.segment_group_size or 0) < 1:
        errors.append("segment pages need a positive group size")
    if model.segment_layout is not None and IdentityValue.PHYSICAL_IC_COUNT not in required(model):
        errors.append("segments from installed lights need the installed light count as a required connect read")
    if model.dreamview is not None and model.dreamview.max_members < 1:
        errors.append("DreamView needs a positive member limit")
    # Axes are checked under every rule outcome: a rule may give a capability and the axis it needs together.
    resolved = outcomes(model)
    if any(Capability.SCENE in m.capabilities and m.scenes is None for m in resolved):
        errors.append("scene capability needs a scene axis")
    if any(Capability.MUSIC in m.capabilities and m.music is None for m in resolved):
        errors.append("music capability needs a music axis")
    if any(Capability.VIDEO in m.capabilities for m in resolved) != (model.video is not None):
        errors.append("video capability and video axis go together")
    if model.default_effect_families is not None and not model.default_effect_families <= set(FAMILY_CATEGORIES):
        errors.append("default effect families must be scenes, music or video")
    if model.music is not None:
        modes = model.music.modes
        if len({m.slug for m in modes}) != len(modes) or len({m.code for m in modes}) != len(modes):
            errors.append("music mode slugs and codes must be unique")
        if any(m == std and m is not std for m in modes for std in STANDARD_MUSIC_MODES):
            errors.append("music modes identical to STANDARD_MUSIC_MODES must come from vocab")

    errors += _identity(model)
    errors += _authoring(model, resolved)
    errors += _video(model, frozenset().union(*(m.video_settings for m in resolved)))
    errors += _templates(model)
    errors += _catalogues(resolved)
    for outcome in resolved:
        errors += [error for error in parts(outcome) if error not in errors]
    return errors


def _catalogues(resolved: tuple[Model, ...]) -> list[str]:
    errors: list[str] = []
    for catalogue in {m.scenes.catalogue for m in resolved if m.scenes is not None}:
        try:
            loaded = scenes(catalogue)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"scene catalogue {catalogue}: {error}")
            continue
        available = {0} | {s.scene_format for s in loaded.values() if s.scene_type is SceneType.LAYERED}
        if any(
            m.scenes is not None
            and m.scenes.catalogue == catalogue
            and (0 not in m.scenes.scene_formats or not m.scenes.scene_formats <= available)
            for m in resolved
        ):
            errors.append(f"scene catalogue {catalogue} has no scenes for the declared scene_formats")
    return errors


def _authoring(model: Model, resolved: tuple[Model, ...]) -> list[str]:
    errors: list[str] = []
    if EffectKind.PAINTED in model.effects and model.paint is None:
        errors.append("painted effects need a paint specification")
    if (
        EffectKind.PAINTED in model.effects
        and model.paint is not None
        and model.paint.addressing == "lights"
        and (not isinstance(model.lights, int) or model.lights < 1)
    ):
        errors.append("light-addressed paint needs at least one physical light")
    if {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED} & model.effects.keys() and model.palette is None:
        errors.append("palette effects need a palette specification")
    if EffectKind.NATIVE_PAINT in model.effects and (not isinstance(model.lights, int) or model.lights < 1):
        errors.append("native paint needs at least one physical light")
    if any(m.paint is not None for m in resolved) and not any(EffectKind.PAINTED in m.effects for m in resolved):
        errors.append("paint specification has no painted effect route")
    if any(m.palette is not None for m in resolved) and not any(
        {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED} & m.effects.keys() for m in resolved
    ):
        errors.append("palette specification has no palette effect route")
    if any(m.layered_presets for m in resolved) and not any(EffectKind.LAYERED in m.effects for m in resolved):
        errors.append("layered presets have no layered effect route")
    if any(m.scenes is not None and m.scenes.geometry is not None for m in resolved) and not any(
        EffectKind.LAYERED in m.effects for m in resolved
    ):
        errors.append("scene geometry has no layered effect route")
    for kind, route in model.effects.items():
        if kind is EffectKind.LAYERED:
            continue
        fields = (route.default_code, route.fixed_code, route.destination_range)
        if all(value is None for value in fields):
            errors.append(f"{kind} route needs start-code handling")
        if route.destination_range is not None:
            low, high = route.destination_range
            if low < 0 or high > 0xFFFF or low > high:
                errors.append(f"{kind} route has an invalid destination range")
        errors += [
            f"{kind} route has an invalid start code"
            for code in (route.default_code, route.fixed_code)
            if code is not None and (isinstance(code, bool) or not 0 <= code <= 0xFFFF)
        ]
    return errors


def parts(model: Model) -> list[str]:
    """Each part is a light with its own name, number and segments of the lamp."""
    names = json.loads(_STRINGS.read_text(encoding="utf-8"))["entity"]["light"]
    errors = [f"add a light name for part {part.key} to strings.json" for part in model.parts if part.key not in names]
    for values, what in (([p.key for p in model.parts], "keys"), ([p.enable for p in model.parts], "numbers")):
        if len(set(values)) != len(values):
            errors.append(f"part {what} must be unique")
    lamp = set(range(1, model.commands.segments + 1))
    errors += [f"part {p.key} must be made of the lamp's segments" for p in model.parts if not set(p.segments) <= lamp]
    return errors


def _identity(model: Model) -> list[str]:
    errors: list[str] = []
    # Identity is read, and the restored state shaped, before any rule applies. Other reads and capabilities may vary.
    fixed = {
        (tuple(step for step in m.status.connect if step.read in IDENTITY_READS), m.status.retained_palette)
        for m in outcomes(model)
    }
    if len(fixed) != 1:
        errors.append("rules must not change identity reads or retained palette")
    if model.status.connect[: len(VERSION_READS)] != VERSION_READS:
        errors.append("a connection reads firmware, then hardware, before anything else, both required")
    errors += [
        f"the {step.read.replace('_', ' ')} is read only when a connection opens, never polled"
        for step in model.status.polled
        if step.read in IDENTITY_READS
    ]
    readable = {IdentityValue(step.read.value) for step in model.status.connect if step.read in IDENTITY_READS}
    readable.add(IdentityValue.PROTOCOL_ID)
    used = frozenset().union(*(rule.uses() for rule in model.rules))
    errors += [
        f"a rule or setup needs the {value.described}, which status.reads never reads"
        for value in sorted((used | required(model)) - readable)
    ]
    justified = used | {IdentityValue.FIRMWARE, IdentityValue.HARDWARE, IdentityValue.PROTOCOL_ID}
    if model.segment_layout is not None:
        justified |= {IdentityValue.PHYSICAL_IC_COUNT}
    errors += [
        f"status.connect reads the {value.described}, which no rule or setup uses"
        for value in sorted(readable - justified)
    ]
    if any(step.read in m.setting_reads for m in outcomes(model) for step in m.status.connect):
        errors.append("exposed registers come from setting_reads, not status.connect")
    return errors
