"""Model checks the type system cannot express; run over every model by test_models.py."""

import json
from dataclasses import replace
from math import isfinite
from pathlib import Path
from typing import Any

from custom_components.ha_govee_led_ble.const import FAMILY_CATEGORIES
from custom_components.ha_govee_led_ble.effects.compiler import compile_content, content_route
from custom_components.ha_govee_led_ble.effects.content import (
    MUSIC_KIND,
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
)
from custom_components.ha_govee_led_ble.effects.templates import music_template, video_template
from custom_components.ha_govee_led_ble.models.catalogue import scenes
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.product import Lights, Product, Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.static_colour import Flagged, WhiteBars, signed
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    IDENTITY_READS,
    RED,
    STRING_COUNTS,
    Capability,
    ConnectRead,
    Control,
    EffectKind,
    LevelSwitchSpec,
    NumberSpec,
    Read,
    Register,
    SectionLayout,
    SelectSpec,
    SensorSpec,
    SwitchSpec,
    Transfer,
    VideoSetting,
)
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from custom_components.ha_govee_led_ble.protocol.frame import schema_root
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.protocol.writers import parts as part_writers
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query, colour_segments
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import mode_colours
from tests.frames import frame
from tests.models import supports_static_restore
from tests.templates import templates

_SEGMENT_CAPABILITIES = {
    Capability.SEGMENT_RGB,
    Capability.SEGMENT_BRIGHTNESS,
    Capability.SEGMENT_COLOUR_TEMP,
}
_MUSIC_LIGHTS = (1, 15, 29, 30, 31, 200, 0xFFF)  # either side of where strips change their sums, and both ends
_INTEGRATION = Path(__file__).parents[2] / "custom_components/ha_govee_led_ble"
_STRINGS = _INTEGRATION / "strings.json"
_TRANSLATIONS = _INTEGRATION / "translations/en.json"

_PLATFORMS: dict[type[Any], tuple[str, ...]] = {
    SwitchSpec: ("switch",),
    SelectSpec: ("select",),
    NumberSpec: ("number",),
    SensorSpec: ("sensor",),
    LevelSwitchSpec: ("switch", "number"),
}


def check(model: Product) -> list[str]:
    errors: list[str] = []
    root = None
    try:
        root = schema_root(model.schema)
        errors += [
            f"schema has no {name} type" for name in ("Write", "Notify", "UploadBody") if not hasattr(root, name)
        ]
    except (ImportError, AttributeError) as error:
        errors.append(
            f"schema {model.schema} is not generated ({error}): add models/{model.product.folder}/{model.schema}.ksy,"
            " then run make protocol"
        )

    if not model.protocols and not model.name_chosen:
        errors.append("no supported protocol IDs")
    for outcome in model.variants:
        if root is not None:
            for condition, name in (
                (Transfer.WORD_INDEX in outcome.transfers, "WordIndexedUploadBody"),
                (Transfer.COUNTED in outcome.transfers, "CountedUploadBody"),
                (bool(outcome.status.bulk or outcome.status.bulk_connect), "BulkPayload"),
            ):
                message = f"schema has no {name} type"
                if condition and not hasattr(root, name) and message not in errors:
                    errors.append(message)
        for family_id, family in outcome.native_families.items():
            route = outcome.effects.get(family.body)
            if route is not None and route.transfer is not family.transfer:
                errors.append(f"native family {family_id} travels in {family.transfer}, its authored route in another")
        errors += _recipes(outcome)
        errors += _listed_music(outcome)
        errors += _settings(outcome)
    errors += _control_translations()
    errors += _identity(model)
    return list(dict.fromkeys(errors))


def _recipes(model: Resolved) -> list[str]:
    errors: list[str] = []
    lights = model.geometry.lights
    has_lights = isinstance(lights, int) and not isinstance(lights, bool) and lights >= 1
    sections = model.geometry.sections
    if isinstance(sections, SectionLayout):
        if sections.per_section < 1 or sections.max_sections < 1:
            errors.append("section layout needs positive per_section and max_sections")
        if not has_lights and not (lights is None and Read.PHYSICAL_IC_COUNT in model.product.required_reads):
            errors.append("section layout needs a positive nominal light count")
    counted = Read.PHYSICAL_IC_COUNT in model.product.required_reads or model.status.reports_light_count
    if counted and not (model.geometry.physical_limit and model.geometry.odd_count):
        errors.append("a lamp that counts its lights states the most it may count and what an unusable count becomes")
    if any(callable(design.editor.choices) for design in model.designs) and not has_lights:
        errors.append("layered recipe needs a positive light count")
    return errors


def _listed_music(model: Resolved) -> list[str]:
    """Every effect a lamp lists must work for any light count, at each end of what it lets someone change."""
    spec = model.music_spec
    if spec is None:
        return []
    errors: list[str] = []
    menu = spec.programmes
    if not isinstance(menu, tuple) and not model.lights:
        errors.append("music for a light count needs a positive light count")
    for lights in {model.lights or 1} if isinstance(menu, tuple) else sorted({model.lights or 1, *_MUSIC_LIGHTS}):
        at_count = replace(
            model,
            declarations=tuple(
                replace(item, count=lights) if isinstance(item, Lights) else item for item in model.declarations
            ),
        )
        modes = menu if isinstance(menu, tuple) else menu(lights)
        for name, values in (("slugs", [mode.slug for mode in modes]), ("codes", [mode.code for mode in modes])):
            if len(set(values)) != len(values):
                errors.append(f"music {name} repeat at {lights} lights")
        for mode in modes:
            styles = (None, True, False) if mode.supports_calm else (None,)
            edits = [intents.MusicIntent(mode.slug, calm=calm) for calm in styles]
            for name, setting in mode.parameters.items():
                choices = {
                    "number": (setting.default, setting.minimum, setting.maximum),
                    "switch": (False, True),
                    "select": (setting.default, *setting.options),
                    "colour": (setting.default, RED),
                }[setting.kind]
                edits += [intents.MusicIntent(mode.slug, parameters=((name, value),)) for value in choices]
                written = setting.settings(name, setting.default).keys()
                if mode.preset is None or not written <= mode.preset.settings.keys():
                    errors.append(f"music {mode.slug} {name} writes a setting its upload does not have")
            for edit in edits:
                try:
                    intents.frames(at_count, edit)
                except (KeyError, OverflowError, ValueError) as error:
                    errors.append(f"music {mode.slug} at {lights} lights: {error}")
    return errors


def _control_translations() -> list[str]:
    """Every Control must have the entity and option keys that lamps offer in strings.json and translations/en.json."""
    controls = {*Control, *(name for p in MODELS.values() for each in p.variants for name in each.listed_controls)}
    listed: set[str] = set()
    offered: dict[str, dict[str, set[str] | None]] = {}
    for product in MODELS.values():
        for kind, platforms in _PLATFORMS.items():
            stored = (
                (name, control.spec)
                for variant in product.variants
                if variant.appearance
                for name, control in variant.appearance.controls.items()
                if isinstance(control.spec, kind)
            )
            for control, spec in (*product.control_specs(kind), *stored):
                for platform in platforms:
                    names = {
                        name if isinstance(name, str) else name[0] for name in getattr(spec, "options", ())
                    } or None
                    listed.add(control)
                    shown = getattr(spec, "title", control)
                    known = offered.setdefault(shown, {}).setdefault(platform, names)
                    if known is not None and names is not None:
                        known |= names
    errors = [f"no lamp offers {control}" for control in sorted(controls - listed)]
    for label, path in (("strings.json", _STRINGS), ("translations/en.json", _TRANSLATIONS)):
        entity = json.loads(path.read_text(encoding="utf-8"))["entity"]
        for title, entries in offered.items():
            for platform, names in entries.items():
                entry = entity.get(platform, {}).get(title)
                if not isinstance(entry, dict):
                    errors.append(f"add {platform}.{title} to {label}")
                elif names is not None and set(entry.get("state", {})) != names:
                    errors.append(f"{platform}.{title} state keys in {label} must match {sorted(names)}")
    return errors


def _templates(model: Resolved) -> list[str]:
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
            if cap is None or not isinstance(cap, Capability) or cap in model.capabilities:
                steps = (
                    intents.check_video(model, compiled.intent)
                    if isinstance(compiled.intent, intents.VideoIntent) and model.video and model.video.fresh
                    else intents.steps(model, compiled.intent)
                )
                for step in steps:
                    intents.frames(model, step, defer_edges=True)
        except (EffectError, KeyError, TypeError, ValueError) as error:
            errors.append(f"template {template_id} does not compile: {error}")
    errors += _music_parameters(model)
    errors += _music_targets(model)
    return errors


def _authored(model: Resolved) -> dict[str, dict[str, Any]]:
    authored = dict(templates(model))
    if model.paint is not None and EffectKind.PAINTED in model.effects:
        capacity = model.lights
        if capacity is not None:
            authored["painted"] = {
                "kind": PAINTED_KIND,
                "background": list(model.paint.background),
                "effect": model.paint.default_style,
                "speed": model.paint.speed.start,
                "brightness": model.paint.brightness.start,
                "segments": [None] * capacity,
            }
            if model.paint.background_brightness is not None:
                authored["painted"]["background_brightness"] = model.paint.background_brightness.start
    if model.palette is not None and EffectKind.PALETTE in model.effects:
        family = model.palette.families[0]
        style = family.substyles[0]
        palette = [list(colour) for colour in model.palette.default_colours[: family.palette_max]]
        authored["palette"] = {
            "kind": PALETTE_KIND,
            "family": family.code,
            "style": style.code,
            "speed": family.speed_min,
            "palette": palette,
        }
        if EffectKind.PALETTE_COMBINED in model.effects:
            combined = next((family for family in model.palette.families if family.supports_multi), family)
            authored["palette_combined"] = {
                "kind": PALETTE_COMBINED_KIND,
                "effects": [{"family": combined.code, "style": combined.substyles[0].code}],
                "speed": model.palette.combined_speed_min,
                "palette": [list(colour) for colour in model.palette.default_colours[: combined.palette_max]],
            }
    if Capability.MUSIC in model.capabilities and model.music is not None:
        for mode in model.music.modes:
            authored[f"music:{mode.slug}"] = music_template(model, mode.slug)
    if Capability.VIDEO in model.capabilities and model.video is not None:
        for video_mode in model.video.modes:
            authored[f"video:{video_mode.slug}"] = video_template(model, video_mode.slug)
    return authored


def _music_parameters(model: Resolved) -> list[str]:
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
                            for step in intents.steps(model, compiled.intent):
                                intents.frames(model, step)
                    except (EffectError, KeyError, TypeError, ValueError) as error:
                        errors.append(f"music {mode.slug} parameter {name}={value!r} does not compile: {error}")
    return errors


def _music_targets(model: Resolved) -> list[str]:
    errors = []
    if model.music is not None:
        for mode in model.music.modes:
            for target in mode.colour_targets:
                try:
                    intents.frames(
                        model,
                        intents.MusicIntent(mode.slug, colour=(1, 2, 3), colour_target=target),
                    )
                except (KeyError, TypeError, ValueError) as error:
                    errors.append(f"music {mode.slug} colour target {target} cannot be written: {error}")
    return errors


def _video(model: Resolved, settings: frozenset[str]) -> list[str]:
    """What a video setting needs from the model, and Studio's controls agreeing with it."""
    video = model.video
    if video is None:
        return []
    errors = []
    if VideoSetting.WHITE_BALANCE in settings and not (video.white_balance and video.white_balance.positions):
        errors.append("white balance needs its positions")
    if VideoSetting.BLANK_SCREEN in settings and video.blank_screen is None:
        errors.append("blank screen needs a default policy")
    return errors


def _controls(model: Resolved) -> list[str]:
    errors: list[str] = []
    seen_registers: dict[str, str] = {}
    for control in model.listed_controls:
        if isinstance(spec := model.control_spec(control), SwitchSpec | SelectSpec):
            if (other := seen_registers.get(spec.register)) is not None:
                errors.append(f"controls {other} and {control} both bind register {spec.register}")
            seen_registers[spec.register] = control
    if Register.GRADUAL in model.registers and Read.GRADUAL not in model.status.bulk:
        write_op = intents.frames(model, intents.SetRegister(Register.GRADUAL, 0))[0][1]
        query = model.status.queries.gradual
        assert query is not None
        query_op = query()[1]
        if write_op != query_op:
            errors.append(f"gradual write opcode 0x{write_op:02x} does not match gradual query opcode 0x{query_op:02x}")
    if Control.LIGHT_COUNT in model.controls and (
        not isinstance(model.geometry.sections, SectionLayout) or not model.geometry.lights
    ):
        errors.append("light count control needs a section layout and a positive factory light count")
    if any(action.recounts for action in model.actions) and (
        STRING_COUNTS & model.controls
        or ConnectRead(Read.PHYSICAL_IC_COUNT, optional=False, unless_known=False) not in model.identity_reads
        or Read.SEGMENTS not in model.reads
    ):
        errors.append("installation refresh needs a required light count, section pages and no string selector")
    if STRING_COUNTS & model.controls:
        strings = model.geometry.configured_strings
        if (
            not isinstance(model.geometry.sections, SectionLayout)
            or strings is None
            or min(strings.counts) < 1
            or strings.per_string < 1
            or max(strings.counts) * strings.per_string > (model.geometry.physical_limit or 0)
            or sum(
                ConnectRead(read, optional=False, unless_known=False) in model.identity_reads
                for read in (Read.CONFIGURED_STRINGS, Read.PHYSICAL_IC_COUNT)
            )
            != 1
            or (Read.PHYSICAL_IC_COUNT in model.reads and Read.SEGMENTS not in model.reads)
        ):
            errors.append("configured strings needs a section layout, matching factory capacity and a required read")
    return errors


def _flagged_whites_read_back(model: Resolved) -> bool:
    kelvin = model.commands.kelvin
    for value in (kelvin.low, kelvin.high):
        flag_and_tint = bytes((*RGB_WHITE, 1, *kelvin(value)[1]))
        reply = decode(model, frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, flag_and_tint))
        if not isinstance(reply, Reply) or reply.fields.get(("colour", 1)) != value:
            return False
    return True


def _whole_colour_settings(model: Resolved) -> list[str]:
    errors = []
    colours = mode_colours(model)
    if colours == {1} and (
        model.segments != 1
        or isinstance(model.geometry.sections, SectionLayout)
        or not {Read.COLOUR_MODE, Read.BULK_STATUS} & model.reads
    ):
        errors.append("colour from the mode reply needs a one-segment lamp that reads its mode")
    colour = model.static_colour
    if colour is not None and (colour.read is signed or isinstance(colour.read, Flagged)):
        if colours != {1} or Read.COLOUR_MODE not in model.reads or model.status.bulk:
            errors.append("identity-selected colour layout needs standalone whole-light colour replies")
        if isinstance(colour.read, Flagged) and not _flagged_whites_read_back(model):
            errors.append("flagged colour replies must read back the whites the lamp offers")
    return errors


def _partition(groups: tuple[tuple[int, ...], ...], segments: int) -> bool:
    return all(groups) and sorted(n for group in groups for n in group) == list(range(1, segments + 1))


def _brightness_settings(model: Resolved) -> list[str]:
    groups = model.commands.brightness_groups
    if groups and (Capability.SEGMENT_BRIGHTNESS not in model.capabilities or not _partition(groups, model.segments)):
        return ["brightness groups must partition all sections of a lamp with segment brightness"]
    return []


def _reports_every_colour(model: Resolved) -> bool:
    """The mode reply gives a colour or temperature for each of several sections, and no page is needed."""
    return len(mode_colours(model)) > 1 and not model.white_bars


def _bar_colour_settings(model: Resolved) -> list[str]:
    errors = []
    declared = {model.light.rgb, model.sections.rgb if model.sections else None} - {None}
    if len(declared) > 1:
        errors.append("the light and its sections must declare the same steady colour")
    colours = mode_colours(model)
    if model.status.section_colour is not None and (
        not {Read.COLOUR_MODE, Read.SEGMENTS} <= model.reads or colours or model.white_bars
    ):
        errors.append("section colour reconciliation needs a mode and section pages without another colour source")
    groups = model.commands.kelvin_groups
    if groups and (Capability.SEGMENT_COLOUR_TEMP not in model.capabilities or not _partition(groups, model.segments)):
        errors.append("Kelvin groups must partition all sections of a lamp with segment colour temperature")
    if _reports_every_colour(model):
        if (
            colours != {1, 2}
            or model.segments != 2
            or isinstance(model.geometry.sections, SectionLayout)
            or Read.COLOUR_MODE not in model.reads
            or model.status.bulk
        ):
            errors.append("paired colour needs a two-segment lamp with a standalone mode read")
        if model.settable_colour.write is standard_commands.static_colour:
            errors.append("paired colour needs the lamp's own colour writer")
    if model.white_bars and (
        len(model.white_bars) != 2
        or model.settable_colour.read != WhiteBars(model.white_bars)
        or not _partition(model.white_bars, model.segments)
        or not {Read.COLOUR_MODE, Read.SEGMENTS} <= model.reads
        or model.status.bulk
    ):
        errors.append("bar Kelvin needs two nonempty section groups, a standalone mode read and segment pages")
    return errors


def _paired_colour_confirmation(model: Resolved) -> list[str]:
    if not _reports_every_colour(model):
        return []
    return [
        f"paired {cap} must be confirmed by colour mode"
        for cap in (Capability.SEGMENT_RGB, Capability.SEGMENT_COLOUR_TEMP)
        if cap in model.capabilities and model.evidence(cap) != Read.COLOUR_MODE
    ]


def _section_source(model: Resolved) -> list[str]:
    if model.geometry.configured_strings is None or Read.PHYSICAL_IC_COUNT in model.reads:
        return (
            ["segments from installed lights need the installed light count as a required connect read"]
            if Read.PHYSICAL_IC_COUNT not in model.product.required_reads
            else []
        )
    return (
        ["segments from configured strings need the configured strings as a required connect read"]
        if Read.CONFIGURED_STRINGS not in model.product.required_reads
        else []
    )


def _video_layout(model: Resolved) -> list[str]:
    video = model.video
    if video is None:
        return []
    errors = []
    if (video.contract.compose is None) == (video.fresh is None):
        errors.append("video is written either from complete settings or from the mode the lamp shows")
    if video.fresh is None:
        return errors
    if Read.COLOUR_MODE not in model.reads or any(mode.source not in (0, 1) for mode in video.modes):
        errors.append("fresh video requires movie/game sources and a mode read")
    return errors


def _settings(model: Resolved) -> list[str]:
    errors: list[str] = []
    bar_colour_errors = _bar_colour_settings(model)
    # Checked within this identity: a capability and the read confirming it may come with the same rule.
    given = model.capabilities | model.effects.keys()
    errors += [f"{cap} has no confirmation evidence" for cap in given if model.evidence(cap) is None]
    errors += [
        f"{cap} is confirmed by {read}, which this identity does not read"
        for cap in given
        if (read := model.evidence(cap)) not in (ACK, None) and read not in model.reads
    ]
    errors += _paired_colour_confirmation(model)
    # A paired mode reply carries each section's colour; other mode echoes do not replace segment pages.
    if (
        Read.SEGMENTS in model.reads
        and Capability.SEGMENT_COLOUR_TEMP in model.capabilities
        and model.evidence(Capability.SEGMENT_COLOUR_TEMP) != Read.SEGMENTS
        and not (
            _reports_every_colour(model)
            and not bar_colour_errors
            and model.evidence(Capability.SEGMENT_COLOUR_TEMP) == Read.COLOUR_MODE
        )
    ):
        errors.append("segment colour temperature must be confirmed by segment pages")
    # What a lamp is put back to is what it reports, so a value the pages never carry must be declared as such.
    if (
        supports_static_restore(model)
        and Capability.SEGMENT_BRIGHTNESS in model.capabilities
        and model.evidence(Capability.SEGMENT_BRIGHTNESS) != ACK
        and model.status.queries.segments is colour_segments
    ):
        errors.append("segment brightness is written, but the segment pages this identity reads carry colour only")
    errors += _controls(model)

    cmd = model.commands
    try:
        on_table = cmd.whites is not None and (
            cmd.whites.low < cmd.whites.high and all(cmd.whites(k)[0] == k for k in (cmd.whites.low, cmd.whites.high))
        )
    except KeyError:
        on_table = False
    if cmd.whites is not None and not on_table:
        errors.append("Kelvin range must lie on the companion table")
    if _SEGMENT_CAPABILITIES & model.capabilities and model.segments < 1:
        errors.append("segment capabilities need segments")
    errors.extend(_whole_colour_settings(model) + bar_colour_errors + _brightness_settings(model))
    if Read.SEGMENTS in model.status.reads and (model.status.segment_group_size or 0) < 1:
        errors.append("segment pages need a positive group size")
    if isinstance(model.geometry.sections, SectionLayout):
        errors.extend(_section_source(model))
    if model.dreamview is not None and model.dreamview.max_members < 1:
        errors.append("DreamView needs a positive member limit")
    if Capability.SCENE in model.capabilities and model.scenes is None:
        errors.append("scene capability needs a scene axis")
    if Capability.MUSIC in model.capabilities and model.music is None:
        errors.append("music capability needs a music axis")
    if (Capability.VIDEO in model.capabilities) != (model.video is not None):
        errors.append("video capability and video axis go together")
    errors.extend(_video_layout(model))
    if model.default_effect_families is not None and not model.default_effect_families <= set(FAMILY_CATEGORIES):
        errors.append("default effect families must be scenes, music or video")
    if model.music is not None:
        modes = model.music.modes
        if len({m.slug for m in modes}) != len(modes) or len({m.code for m in modes}) != len(modes):
            errors.append("music mode slugs and codes must be unique")
    errors += _authoring(model)
    errors += _video(model, model.video_settings)
    errors += _templates(model)
    errors += parts(model)
    errors += _catalogue(model)
    return errors


def _catalogue(model: Resolved) -> list[str]:
    errors = []
    if menu := model.scenes:
        try:
            loaded = scenes(menu.catalogue)
            menu.check_speed_names()
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"scene catalogue {menu.catalogue}: {error}")
        else:
            if not any(menu.accepts(scene) for scene in loaded.values()):
                errors.append(f"scene catalogue {menu.catalogue} has no scenes for the declared route")
    return errors


def _authoring(model: Resolved) -> list[str]:
    errors: list[str] = []
    if EffectKind.PAINTED in model.effects and model.paint is None:
        errors.append("painted effects need a paint specification")
    if (
        EffectKind.PAINTED in model.effects
        and model.paint is not None
        and (not isinstance(model.lights, int) or model.lights < 1)
    ):
        errors.append("paint needs at least one physical light")
    if model.paint is not None and model.paint.wire_indices:
        capacity = model.lights
        if not isinstance(capacity, int) or sorted(model.paint.wire_indices) != list(range(capacity)):
            errors.append("paint wire indices must address every position exactly once")
    if {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED} & model.effects.keys() and model.palette is None:
        errors.append("palette effects need a palette specification")
    if EffectKind.NATIVE_PAINT in model.effects and (not isinstance(model.lights, int) or model.lights < 1):
        errors.append("native paint needs at least one physical light")
    if model.paint is not None and EffectKind.PAINTED not in model.effects:
        errors.append("paint specification has no painted effect route")
    if model.palette is not None and not {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED} & model.effects.keys():
        errors.append("palette specification has no palette effect route")
    if model.layered_presets and EffectKind.LAYERED not in model.effects:
        errors.append("layered presets have no layered effect route")
    for kind, route in model.effects.items():
        destination = route.destination_range is not None and route.fixed_code is None
        if route.editor is not None and (
            route.transfer not in (Transfer.BYTE_INDEX, Transfer.WORD_INDEX, Transfer.BATCHED) or not destination
        ):
            errors.append(f"{kind} encoded upload needs A3 or A4 and a selectable destination")
        if kind == EffectKind.LAYERED:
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


def parts(model: Resolved) -> list[str]:
    """Each part is a light with its own name, number and segments of the lamp."""
    names = json.loads(_STRINGS.read_text(encoding="utf-8"))["entity"]
    errors = [
        f"add a {platform} name for part {part.key} to strings.json"
        for part in model.parts
        for platform, title in (("light", part.title), ("switch", f"{part.title}_enabled"))
        if title not in names[platform]
    ]
    for values, what in (([p.key for p in model.parts], "keys"), ([p.enable for p in model.parts], "numbers")):
        if len(set(values)) != len(values):
            errors.append(f"part {what} must be unique")
    lamp = set(range(1, model.segments + 1))
    if ("white_kelvin", 3) in model.status.part_status.put_back:
        bounds = [p.controls.white.kelvin.display_bounds for p in model.parts if p.key == "bottom" and p.controls.white]
        if len(bounds) != 1 or bounds[0][0] > bounds[0][1]:
            errors.append("source detail replies need ordered Kelvin bounds")
    errors += [f"{name} is not a request" for name in model.own.commands if not hasattr(intents, name)]
    errors += [f"part {p.key} must be made of the lamp's segments" for p in model.parts if not set(p.segments) <= lamp]
    if model.status.part_status.individual and (
        not model.parts
        or any(type(p.enable) is not int or not 0 <= p.enable < 3 for p in model.parts)
        or model.commands.writers.part_enable not in (part_writers.enable, part_writers.indexed_enable)
        or model.commands.writers.part_mask is not None
        or Read.PARTS in model.status.bulk
    ):
        errors.append("indexed parts need indices 0..2, a part writer and no combined part read or write")
    return errors


def _version_checks(model: Product) -> set[Read]:
    # Inventory probes start at missing and zero. Version predicates add their boundaries.
    return {
        read
        for variant in model.variants
        for read, version in (
            (Read.HARDWARE, variant.unit.hardware),
            (Read.WIFI_FIRMWARE, variant.unit.wifi_firmware),
            (Read.WIFI_HARDWARE, variant.unit.wifi_hardware),
        )
        if version.boundaries and version.boundaries - {None, "0.00.00"}
    }


def _identity(model: Product) -> list[str]:
    errors: list[str] = []
    # Identity is read, and the restored state shaped, before any rule applies; a name-chosen controller may read less.
    variants = model.variants
    fixed = {
        (
            m.unit.name_chosen,
            m.identity_reads,
            m.status.bulk_connect,
            m.product.connection.section_pages_report_static_appearance_in_any_mode,
        )
        for m in variants
    }
    if len(fixed) != len({each[0] for each in fixed}):
        errors.append("rules must not change identity reads or what section pages report")
    reads = model.identity_reads
    if any(step.read not in IDENTITY_READS for step in reads):
        errors.append("identity_reads must not request state before resolving the model")
    if len({step.read for step in reads}) != len(reads):
        errors.append("identity_reads must not duplicate a query")
    if any(step.read in IDENTITY_READS for m in variants for step in m.status.connect):
        errors.append("identity queries belong in identity_reads, not status.connect")
    if model.connection.bulk_connect and {step.read for step in reads} - {Read.CONFIGURED_STRINGS}:
        errors.append("a combined identity reply replaces every identity read but the string count")
    versions = connect_reads(versions=("firmware", "hardware"))
    prefix = reads[: len(versions)]
    used = model.required_reads | _version_checks(model)
    optional = {Read.HARDWARE} if Read.HARDWARE not in used else set()
    if not model.connection.bulk_connect and (
        tuple(step.read for step in prefix) != tuple(step.read for step in versions)
        or any(step.optional and step.read not in optional for step in prefix)
    ):
        errors.append(
            "a connection reads firmware, then hardware, before anything else; only unused hardware is optional"
        )
    for step in {step for m in variants for step in m.connect_reads}:
        if (interval := step.reply_interval) is not None:
            if not isfinite(interval) or interval <= 0:
                errors.append(f"{step.read}: reply_interval must be finite and positive")
            if step.optional or step.read not in IDENTITY_READS:
                errors.append(f"{step.read}: reply_interval belongs only on required identity reads")
    errors += [
        f"the {step.read.replace('_', ' ')} is read only when a connection opens, never polled"
        for step in {step for m in variants for step in m.status.polled}
        if step.read in IDENTITY_READS
    ]
    readable = {step.read for step in reads if step.read in IDENTITY_READS}
    if model.connection.bulk_connect:
        readable.update((Read.FIRMWARE, Read.HARDWARE))
        readable.update(used & {Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE})
        if Read.PHYSICAL_IC_COUNT in model.connection.bulk_connect:
            readable.add(Read.PHYSICAL_IC_COUNT)
    readable.add(Read.PROTOCOL_ID)
    errors += [
        f"a rule or setup needs the {value.value}, which status.reads never reads" for value in sorted(used - readable)
    ]
    justified = used | {Read.FIRMWARE, Read.HARDWARE, Read.PROTOCOL_ID}
    if any(
        isinstance(raw.geometry.sections, SectionLayout)
        or raw.layer_limits is not None  # Studio holds a layer's counts to it
        or any(callable(design.editor.choices) for design in raw.designs)
        or (raw.music_spec is not None and not isinstance(raw.music_spec.programmes, tuple))
        or raw.paint is not None
        for raw in variants
    ):
        justified |= {Read.PHYSICAL_IC_COUNT}
    if any(m.geometry.configured_strings is not None for m in variants):
        justified |= {Read.CONFIGURED_STRINGS}
    errors += [
        f"identity requests the {value.value}, which no rule or setup uses" for value in sorted(readable - justified)
    ]
    if any(step.read in m.setting_reads for m in variants for step in m.status.connect):
        errors.append("exposed registers come from setting_reads, not status.connect")
    return errors
