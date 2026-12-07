"""Model checks the type system cannot express; run over every model by test_models.py."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import MISSING, fields
from itertools import combinations
from pathlib import Path
from typing import Any

from custom_components.ha_govee_led_ble.const import FAMILY_CATEGORIES
from custom_components.ha_govee_led_ble.models.catalogue import scenes, studio
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    IDENTITY_READS,
    VERSION_READS,
    Cap,
    IdentityValue,
    Model,
    Read,
    VideoSetting,
    facet,
    outcomes,
    required,
)
from custom_components.ha_govee_led_ble.protocol.frame import schema_root

_SEGMENT_CAPS = {Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP}
_STRINGS = Path(__file__).parents[2] / "custom_components/ha_govee_led_ble/strings.json"


def check(model: Model) -> list[str]:
    errors: list[str] = []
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
    for outcome in outcomes(model):  # authored native content travels as its family's route says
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
    # Every identity a lamp can have must make a whole model.
    for resolved in outcomes(model):
        errors += [error for error in _settings(resolved) if error not in errors]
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


def _video(model: Model, settings: frozenset[VideoSetting], facts: dict[str, Any] | None) -> list[str]:
    """What a video setting needs from the model, and Studio's controls agreeing with it."""
    video = model.video
    if video is None:
        return []
    errors = []
    if VideoSetting.WHITE_BALANCE in settings and not video.white_balance:
        errors.append("white balance needs its positions")
    if VideoSetting.RELATIVE_BRIGHTNESS in settings and not video.edges:
        errors.append("relative brightness needs its edges")
    if VideoSetting.BLANK_SCREEN in settings and video.blank_screen is None:
        errors.append("blank screen needs a default policy")
    if facts is not None:
        catalogue = facts["catalogue"]
        controls = catalogue["video_controls"]
        if [mode["id"] for mode in catalogue["video_modes"]] != [mode.slug for mode in video.modes]:
            errors.append("Effect Studio video modes must match the model's")
        if video.white_balance and (controls["white_balance"]["minimum"], controls["white_balance"]["maximum"]) != (
            1,
            len(video.white_balance),
        ):
            errors.append("Effect Studio white balance positions must match the model's")
        if video.edges and tuple(controls["brightness_zones"]) != video.edges:
            errors.append("Effect Studio brightness zones must match the model's edges")
    return errors


def _settings(model: Model) -> list[str]:
    errors: list[str] = []
    # Checked within this identity: a capability and the read confirming it may come with the same rule.
    given = model.caps | model.effects.keys()
    errors += [f"{cap} has no confirmation evidence: add it to confirm" for cap in given - set(model.confirm)]
    errors += [
        f"{cap} is confirmed by {read}, which this identity does not read"
        for cap in given
        if (read := model.evidence(cap)) not in (ACK, None) and read not in model.reads
    ]
    # An acknowledgement or a colour-mode echo does not show what each segment renders, where the pages can be read.
    if Read.SEGMENTS in model.reads and model.confirm.get(Cap.SEGMENT_COLOUR_TEMP, Read.SEGMENTS) != Read.SEGMENTS:
        errors.append("segment colour temperature must be confirmed by segment pages")
    # What a lamp is put back to is what it reports: one that writes a value it never reads can never be put back.
    if model.restorable and Cap.SEGMENT_BRIGHTNESS in model.caps and model.status.segment_query != "segments":
        errors.append("segment brightness is written, but the segment pages this identity reads carry colour only")

    cmd = model.commands
    try:
        on_table = cmd.kelvin.low < cmd.kelvin.high and all(
            cmd.kelvin(k)[0] == k for k in (cmd.kelvin.low, cmd.kelvin.high)
        )
    except KeyError:
        on_table = False
    if not on_table:
        errors.append("Kelvin range must lie on the companion table")
    if _SEGMENT_CAPS & model.caps and cmd.segments < 1:
        errors.append("segment capabilities need segments")
    if Read.SEGMENTS in model.status.reads and (model.status.segment_group_size or 0) < 1:
        errors.append("segment pages need a positive group size")
    if model.installed is not None and IdentityValue.PHYSICAL_IC_COUNT not in required(model):
        errors.append("segments from installed lights need the installed light count as a required connect read")
    # Axes are checked under every rule outcome: a rule may give a capability and the axis it needs together.
    resolved = outcomes(model)
    if any(Cap.SCENE in m.caps and m.scenes is None for m in resolved):
        errors.append("scene capability needs a scene axis")
    if any(Cap.MUSIC in m.caps and m.music is None for m in resolved):
        errors.append("music capability needs a music axis")
    if any(Cap.VIDEO in m.caps for m in resolved) != (model.video is not None):
        errors.append("video capability and video axis go together")
    if model.default_effect_families is not None and not model.default_effect_families <= set(FAMILY_CATEGORIES):
        errors.append("default effect families must be scenes, music or video")
    if model.music is not None:
        modes = model.music.modes
        if len({m.slug for m in modes}) != len(modes) or len({m.code for m in modes}) != len(modes):
            errors.append("music mode slugs and codes must be unique")

    errors += _identity(model)
    facts = studio(model.folder)
    if facts is None and any(m.effects for m in resolved):
        errors.append("uploaded effects need Effect Studio facts: add studio.json")
    maxima = {m.music.sensitivity_max for m in resolved if m.music is not None}
    if facts is not None and maxima:  # Studio offers the widest scale; a lamp with a shorter one runs its top
        limits = facts["catalogue"]["limits"]
        if (limits["music_sensitivity_min"], limits["music_sensitivity_max"]) != (0, max(maxima)):
            errors.append("Effect Studio music sensitivity must match the model's")

    errors += _video(model, frozenset().union(*(m.video_settings for m in resolved)), facts)
    for outcome in resolved:
        errors += [error for error in parts(outcome) if error not in errors]

    named = {(m.scenes.catalogue, m.scenes.compatible) for m in resolved if m.scenes is not None}
    for catalogue in {name for pair in named for name in pair if name is not None}:
        try:
            scenes(catalogue)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"scene catalogue {catalogue}: {error}")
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
    return errors
