"""Model checks the type system cannot express; run over every model by test_models.py."""

from dataclasses import MISSING, fields

from custom_components.ha_govee_led_ble.models.catalogue import scenes, studio
from custom_components.ha_govee_led_ble.models.versions import parse
from custom_components.ha_govee_led_ble.models.vocab import ACK, Cap, Model, Read, outcomes
from custom_components.ha_govee_led_ble.protocol.frame import schema_root

_SEGMENT_CAPS = {Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP}


def check(model: Model) -> list[str]:
    errors: list[str] = []
    try:
        root = schema_root(model.schema)
        errors += [
            f"schema has no {name} type" for name in ("Write", "Notify", "UploadBody") if not hasattr(root, name)
        ]
    except (ImportError, AttributeError) as error:
        errors.append(f"schema {model.schema} is not generated: {error}")

    if not model.protocol_ids:
        errors.append("no supported protocol IDs")
    # One place per setting: a setting a rule gives is left at its default on the model and given by no other rule.
    # A required setting has no default; the model's value reads identity before rules apply, so it is one of the
    # rule's own outcomes.
    defaults = {f.name: f.default for f in fields(Model)}
    given: list[str] = []
    for rule in model.rules:
        keys = rule.otherwise.keys()
        given += keys
        if not rule.mirrors.strip():
            errors.append("every rule names the reference check it copies")
        if not keys or any(case.then.keys() != keys for case in rule.cases):
            errors.append(f"rule {rule.mirrors!r}: every case must give the same settings")
        errors += [f"{key} is not a model setting" for key in keys if key not in defaults]
        if "pacing" in keys:  # identity is read with the model's own pacing, before any rule can apply
            errors.append(f"rule {rule.mirrors!r}: pacing cannot depend on identity")
        given_by_rule = [rule.otherwise, *(case.then for case in rule.cases)]
        errors += [
            f"{key} is set on the model and by a rule"
            for key in keys & defaults.keys()
            if (
                getattr(model, key) not in [outcome[key] for outcome in given_by_rule]
                if defaults[key] is MISSING
                else getattr(model, key) != defaults[key]
            )
        ]
        whens = [when for case in rule.cases for when in case.when]
        bounds = [b for when in whens for b in (when.firmware_at_least, when.hardware_at_least)]
        errors += [f"rule {rule.mirrors!r}: bad version {b!r}" for b in bounds if b and parse(b) is None]
    if len(set(given)) != len(given):
        errors.append("a setting is given by more than one rule")

    if errors:
        return errors
    # Every combination of rule outcomes must make a whole model.
    for resolved in outcomes(model):
        errors += [error for error in _settings(resolved) if error not in errors]
    return errors


def _settings(model: Model) -> list[str]:
    errors: list[str] = []
    errors += [f"{cap} has no confirmation evidence" for cap in model.caps - set(model.confirm)]
    errors += [
        f"{cap} is confirmed by {read}, which the model cannot read"
        for cap, read in model.confirm.items()
        if read != ACK and read not in model.status.reads
    ]
    # An acknowledgement or a colour-mode echo does not show what each segment renders.
    if model.confirm.get(Cap.SEGMENT_COLOUR_TEMP, Read.SEGMENTS) != Read.SEGMENTS:
        errors.append("segment colour temperature must be confirmed by segment pages")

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
    if model.status.segment_group_size < 1:
        errors.append("segment group size must be positive")
    if Cap.SCENE in model.caps and model.scenes is None:
        errors.append("scene capability needs a scene axis")
    if Cap.MUSIC in model.caps and model.music is None:
        errors.append("music capability needs a music axis")
    if model.music is not None:
        modes = model.music.modes
        if len({m.slug for m in modes}) != len(modes) or len({m.code for m in modes}) != len(modes):
            errors.append("music mode slugs and codes must be unique")

    # Entities and the reads that make a device ready are decided before identity, so no rule may change them.
    fixed = {(m.caps, m.status.reads, m.status.retained_palette) for m in outcomes(model)}
    if len(fixed) != 1:
        errors.append("rules must not change capabilities, status reads or retained palette")
    if not model.studio_categories <= {"effects", "multi_layered", "advanced"}:
        errors.append("unknown Effect Studio category")
    facts = studio(model.folder)
    if facts is not None and model.music is not None:
        limits = facts["catalogue"]["limits"]
        if (limits["music_sensitivity_min"], limits["music_sensitivity_max"]) != (0, model.music.sensitivity_max):
            errors.append("Effect Studio music sensitivity must match the model's")

    if model.scenes is not None:
        try:
            scenes(model.scenes.catalogue)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"scene catalogue {model.scenes.catalogue}: {error}")
    return errors
