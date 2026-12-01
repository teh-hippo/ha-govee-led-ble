"""Qualified music requests, prepared in full before any control side effects."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any, overload

from kaitaistruct import KaitaiStructError

from .const import ModelProfile, ReadDomain, get_profile
from .generated_protocol_adapter import build_music_mode, build_power
from .music_protocol import H6046CommandWrite, music_code_for, music_codebook, music_mode_has_parameter_write
from .music_semantics import (
    COMPANION_MUSIC_LAYOUTS,
    MusicVariant,
    MusicZone,
    compile_music_parameters,
    encode_music_selector_parameters,
    music_body_params_for_mode,
    music_parameters_available,
    music_selector_params_for_mode,
    music_variant,
    retained_music_profile,
)
from .protocol_core import H607cMusicWrite
from .protocol_music_params import (
    encode_music_parameters,
    encode_native_music_zones,
    music_default_palette,
    native_music_zone_body,
    parse_music_parameters,
)
from .transport import fragment_a3


class MusicGeometryNotReadyError(ValueError):
    """This music request needs the installed IC count before compilation."""

    def __init__(self) -> None:
        super().__init__("The light must confirm its installed layout before applying these music settings.")


@dataclass(frozen=True, slots=True)
class _PreparedMusicRequest:
    mode_code: int
    variant: MusicVariant | None
    parameters: dict[str, int | bool | str]
    targets: tuple[tuple[tuple[int, int, int] | None, dict[str, int]], ...]
    packets: tuple[bytes, ...]
    body: bytes | None


type MusicWrite = tuple[bytes, Mapping[str, Any]]


@dataclass(frozen=True, slots=True)
class MusicWriteSequence(Sequence[MusicWrite]):
    writes: tuple[MusicWrite, ...] = ()
    first_upload: int | None = None
    last_upload: int | None = None
    body: tuple[str, bytes] | None = None
    palette: tuple[str, tuple[tuple[int, int, int], ...]] | None = None
    parameter_keys: tuple[str, ...] | None = None
    unknown_style: bool = False

    @overload
    def __getitem__(self, index: int) -> MusicWrite: ...

    @overload
    def __getitem__(self, index: slice) -> tuple[MusicWrite, ...]: ...

    def __getitem__(self, index: int | slice) -> MusicWrite | tuple[MusicWrite, ...]:
        return self.writes[index]

    def __len__(self) -> int:
        return len(self.writes)


def _music_selector_targets(
    colour: tuple[int, int, int] | None, parameters: Mapping[str, int], profile: ModelProfile
) -> tuple[tuple[tuple[int, int, int] | None, dict[str, int]], ...]:
    if not profile.music_grammar_has("music_selector_bar_parameters"):
        return ((colour, dict(parameters)),)
    if parameters.get("fixed_colour") == 0:
        return ((None, {}),)
    left, right = int(H6046CommandWrite.BarFlag.left), int(H6046CommandWrite.BarFlag.right)
    colours = {
        bar: ((value >> 16) & 255, (value >> 8) & 255, value & 255)
        for bar in ("left", "right")
        if (value := parameters.get(f"{bar}_colour")) is not None
    }
    if not colours:
        if parameters.get("fixed_colour") and colour is None:
            raise ValueError("fixed music colour requires a known bar colour")
        return ((colour, {}),)
    if colour is not None:
        colours = {"left": colour, "right": colour, **colours}
    if len(colours) == 2 and colours["left"] == colours["right"]:
        return ((colours["left"], {"bar_mask": left | right}),)
    return tuple(
        (colours[bar], {"bar_mask": mask}) for bar, mask in (("left", left), ("right", right)) if bar in colours
    )


def build_music_params(
    mode: int,
    parameters: Mapping[str, Any],
    palette: list[tuple[int, int, int]] | None = None,
    *,
    profile: ModelProfile,
    calm: bool = False,
) -> list[bytes]:
    if type(mode) is not int or mode not in (music_codebook(profile)[slug] for slug in profile.music_modes):
        raise ValueError("unsupported music mode")
    if not isinstance(calm, bool):
        raise ValueError("music style must be a boolean")
    variant = music_variant(profile, mode)
    compiled = compile_music_parameters(parameters, mode, profile)
    body = _encode_music_companion(variant, compiled, palette, profile=profile, calm=calm)
    return [] if body is None else fragment_a3(0x41, body)


def _encode_music_companion(
    variant: MusicVariant | None,
    compiled: dict[str, int | bool | str],
    palette: list[tuple[int, int, int]] | None,
    *,
    profile: ModelProfile,
    calm: bool,
) -> bytes | None:
    if not isinstance(calm, bool):
        raise ValueError("music style must be a boolean")
    if variant is None or variant.layout is None:
        if (
            any(spec.profile_key in compiled for spec in (() if variant is None else variant.parameters))
            or palette is not None
            or (variant is not None and (variant.template or variant.parameters))
        ):
            raise ValueError("music parameter layout is unqualified")
        return None
    if not music_parameters_available(profile, variant):
        if palette is not None:
            raise ValueError("music parameters require known physical IC count")
        return None
    try:
        body = encode_music_parameters(
            variant, compiled, palette=palette, calm=calm, physical_ic_count=profile.physical_ic_count
        )
    except (KaitaiStructError, EOFError) as error:
        raise ValueError("music parameter layout or palette is invalid") from error
    return body


def prepare_music_request(
    model: str,
    mode: str,
    sensitivity: int,
    colour: tuple[int, int, int] | None,
    calm: bool,
    parameters: Mapping[str, Any],
    *,
    include_parameters: bool = True,
    profile: ModelProfile | None = None,
    palette: Sequence[tuple[int, int, int]] | None = None,
) -> tuple[bytes, ...]:
    return _prepare_music_request(
        model,
        mode,
        sensitivity,
        colour,
        calm,
        parameters,
        include_parameters=include_parameters,
        profile=profile,
        palette=palette,
    ).packets


def _prepare_music_request(
    model: str,
    mode: str,
    sensitivity: int,
    colour: tuple[int, int, int] | None,
    calm: bool,
    parameters: Mapping[str, Any],
    *,
    include_parameters: bool,
    profile: ModelProfile | None,
    palette: Sequence[tuple[int, int, int]] | None,
) -> _PreparedMusicRequest:
    profile = get_profile(model) if profile is None else profile
    if mode not in profile.music_modes:
        raise ValueError(f"{model} does not support music mode {mode}")
    mode_code = music_code_for(model, mode, profile=profile)
    variant = music_variant(profile, mode_code)
    compiled = compile_music_parameters(parameters, mode_code, profile)
    if colour is None and variant is not None and variant.fixed_colour_default is not None:
        raise ValueError("This music mode requires a fixed colour")
    if palette is not None and (variant is None or variant.palette_bounds is None):
        raise ValueError("music mode does not support an authored palette")
    if palette is not None and not include_parameters:
        raise ValueError("music palette requires a parameter upload")
    body = (
        _encode_music_companion(
            variant, compiled, None if palette is None else list(palette), profile=profile, calm=calm
        )
        if include_parameters and music_mode_has_parameter_write(model, mode_code, profile=profile)
        else None
    )
    companion = [] if body is None else fragment_a3(0x41, body)
    selector_parameters = encode_music_selector_parameters(compiled, mode_code, profile)
    targets = _music_selector_targets(colour, selector_parameters, profile)
    selectors = tuple(
        build_music_mode(
            mode_code, sensitivity, target_colour, calm, model, profile=profile, selector_parameters=target_parameters
        )
        for target_colour, target_parameters in targets
    )
    control = (*companion, *selectors) if profile.music_upload_before_selector else (*selectors, *companion)
    return _PreparedMusicRequest(
        mode_code, variant, compiled, targets, (build_power(True, model, profile=profile), *control), body
    )


def validate_music_profile_request(
    model: str,
    mode: str,
    sensitivity: int,
    colour: tuple[int, int, int] | None,
    calm: bool | None,
    parameters: Mapping[str, Any],
    *,
    profile: ModelProfile | None = None,
    palette: Sequence[tuple[int, int, int]] | None = None,
) -> tuple[bool, dict[str, int | bool | str]]:
    """Validate authoring settings without constructing device packets."""
    profile = get_profile(model) if profile is None else profile
    if mode not in profile.music_modes:
        raise ValueError(f"{model} does not support music mode {mode}")
    mode_code = music_code_for(model, mode, profile=profile)
    variant = music_variant(profile, mode_code)
    if calm is not None and (variant is None or not variant.supports_style):
        raise ValueError(f"music mode {mode} does not support a style setting")
    if colour is not None and not (profile.supports_music_color and (variant is None or variant.supports_fixed_colour)):
        raise ValueError(f"{model} does not support a fixed music colour")
    if not profile.music_sensitivity_min <= sensitivity <= profile.music_sensitivity_max:
        raise ValueError("Music sensitivity is outside this device profile's range")
    if colour is None and variant is not None and variant.fixed_colour_default is not None:
        raise ValueError("This music mode requires a fixed colour")
    if palette is not None:
        if variant is None or variant.palette_bounds is None:
            raise ValueError("music mode does not support an authored palette")
        if not variant.palette_bounds[0] <= len(palette) <= variant.palette_bounds[1]:
            raise ValueError("Music palette is outside this device profile's bounds")
    if (
        variant is not None
        and profile.physical_ic_count is None
        and profile.segment_count_ic_divisor is not None
        and profile.can_read(ReadDomain.PHYSICAL_IC_COUNT)
        and (
            variant.requires_physical_ic_count
            or any(
                spec.requires_physical_ic_count and (not spec.optional or spec.profile_key in parameters)
                for spec in variant.parameters
            )
        )
    ):
        raise MusicGeometryNotReadyError
    if palette is not None and variant is not None:
        if not music_parameters_available(profile, variant):
            raise ValueError("music parameters require known physical IC count")
    if (
        variant is not None
        and variant.layout is not None
        and music_parameters_available(profile, variant)
        and music_mode_has_parameter_write(model, mode_code, profile=profile)
    ):
        try:
            parse_music_parameters(variant, variant.template)
        except (KaitaiStructError, EOFError) as error:
            raise ValueError("music parameter layout or palette is invalid") from error
    resolved_calm = calm if calm is not None else variant.calm_default if variant and variant.supports_style else False
    return resolved_calm, compile_music_parameters(parameters, mode_code, profile)


def resolve_music_profile(
    model: str,
    mode: str,
    sensitivity: int,
    colour: tuple[int, int, int] | None,
    calm: bool | None,
    parameters: Mapping[str, Any],
    *,
    profile: ModelProfile | None = None,
    palette: Sequence[tuple[int, int, int]] | None = None,
    original_body: bytes | None = None,
) -> tuple[bool, dict[str, int | bool | str], tuple[bytes, ...]]:
    """Resolve the complete validated request into the target's device operations."""
    profile = get_profile(model) if profile is None else profile
    resolved_calm, compiled = validate_music_profile_request(
        model, mode, sensitivity, colour, calm, parameters, profile=profile, palette=palette
    )
    if original_body is None:
        prepared = _prepare_music_request(
            model,
            mode,
            sensitivity,
            colour,
            resolved_calm,
            parameters,
            include_parameters=True,
            profile=profile,
            palette=palette,
        )
        return resolved_calm, prepared.parameters, prepared.packets
    packets = tuple(
        packet
        for packet, _ in prepare_music_profile_writes(
            model,
            mode,
            sensitivity,
            colour,
            resolved_calm,
            parameters,
            profile=profile,
            palette=palette,
            original_body=original_body,
        )
    )
    return resolved_calm, compiled, packets


def default_music_zones(profile: ModelProfile, mode: str) -> tuple[MusicZone, ...] | None:
    variant = music_variant(profile, music_codebook(profile).get(mode, -1))
    if profile.music_grammar_has("multi_native_music") and variant is not None and variant.mode_code == 130:
        from .h60b0_effects import h60b0_music_zones

        return h60b0_music_zones(variant.template)
    if (
        not profile.music_grammar_has("native_music_selector", "native_sources")
        or variant is None
        or variant.mode_code != H607cMusicWrite.MusicMode.paired
    ):
        return None
    root = parse_music_parameters(variant, variant.template)
    names = {code: slug for slug, code in music_codebook(profile).items()}
    return tuple(
        MusicZone(name, names[int(zone.mode)], body=native_music_zone_body(zone))
        for (name, _, _), zone in zip(profile.native_zones, (root.body.pole, root.body.base), strict=True)
    )


def build_zoned_music_body(profile: ModelProfile, mode: str, zones: tuple[MusicZone, ...]) -> bytes:
    if profile.music_grammar_has("multi_native_music") and mode == "combined":
        from .h60b0_effects import encode_h60b0_music_zones

        return encode_h60b0_music_zones(profile, zones)
    variant = music_variant(profile, music_codebook(profile).get(mode, -1))
    if (
        not profile.music_grammar_has("native_music_selector", "native_sources")
        or variant is None
        or variant.mode_code != H607cMusicWrite.MusicMode.paired
        or len(zones) != 2
        or len(profile.native_zones) != 2
    ):
        raise ValueError("music mode does not support independent native zones")
    bodies = []
    for zone, (name, _, budget) in zip(zones, profile.native_zones, strict=True):
        if (
            not isinstance(zone, MusicZone)
            or zone.id != name
            or zone.mode not in profile.music_modes
            or zone.mode == mode
        ):
            raise ValueError("music zone identity or mode is unsupported")
        child_profile = replace(profile, physical_ic_count=budget)
        code = music_codebook(child_profile)[zone.mode]
        child_variant = music_variant(child_profile, code)
        if child_variant is None or child_variant.layout != variant.layout or not child_variant.evidence:
            raise ValueError("music zone layout is unqualified")
        compiled = compile_music_parameters(zone.parameters, code, child_profile)
        if zone.body is not None:
            validate_music_body(zone.body, zone.mode, profile=child_profile)
            child_variant = replace(child_variant, template=zone.body)
            compiled = {key: compiled[key] for key in zone.parameters}
        body = encode_music_parameters(
            child_variant,
            compiled,
            palette=None if zone.palette is None else list(zone.palette),
            calm=None,
            physical_ic_count=budget,
            preserve_companions=zone.body is not None,
        )
        bodies.append(body)
    return encode_native_music_zones(variant, tuple(bodies))


def prepare_music_profile_writes(
    model: str,
    mode: str,
    sensitivity: int,
    colour: tuple[int, int, int] | None,
    calm: bool,
    parameters: Mapping[str, Any],
    *,
    profile: ModelProfile | None = None,
    include_parameters: bool = True,
    palette: Sequence[tuple[int, int, int]] | None = None,
    original_body: bytes | None = None,
) -> MusicWriteSequence:
    """Pair validated packets with retained state installed at their physical attempt."""
    profile = get_profile(model) if profile is None else profile
    if original_body is not None:
        if not include_parameters or palette is not None or parameters:
            raise ValueError("original music body cannot be combined with authored parameters")
        validate_music_body(original_body, mode, profile=profile)
    prepared = _prepare_music_request(
        model,
        mode,
        sensitivity,
        colour,
        calm,
        parameters,
        profile=profile,
        include_parameters=include_parameters and original_body is None,
        palette=palette,
    )
    mode_code, compiled, variant = prepared.mode_code, prepared.parameters, prepared.variant
    packets = prepared.packets
    if original_body is not None:
        power, selector = packets
        upload = fragment_a3(0x41, original_body)
        packets = (power, *upload, selector) if profile.music_upload_before_selector else (power, selector, *upload)
    states: list[dict[str, Any]] = [{} for _ in packets]
    states[0] = {"is_on": True}
    targets = prepared.targets
    selector_count = len(targets)
    selector_index = len(packets) - selector_count if profile.music_upload_before_selector else 1
    selector_state = {
        "music_sensitivity": sensitivity,
        "music_color": colour,
        "music_calm": calm,
        "music_mode": mode,
        "video_mode": "off",
        "effect": None,
        "diy_code": None,
        **{
            spec.key: compiled[spec.profile_key]
            for spec in music_selector_params_for_mode(mode_code, profile)
            if spec.profile_key in compiled
        },
    }
    for offset, (target_colour, target_parameters) in enumerate(targets):
        state = dict(selector_state)
        if profile.music_grammar_has("music_selector_bar_parameters") and variant and variant.supports_fixed_colour:
            left, right = int(H6046CommandWrite.BarFlag.left), int(H6046CommandWrite.BarFlag.right)
            state["music_color"] = (
                target_colour if target_parameters.get("bar_mask", left | right) == left | right else None
            )
            for bar, mask in (("left", left), ("right", right)):
                state.pop(f"music_{bar}_colour", None)
                if target_colour is not None and target_parameters.get("bar_mask", left | right) & mask:
                    red, green, blue = target_colour
                    state[f"music_{bar}_colour"] = (red << 16) | (green << 8) | blue
            state["music_fixed_colour"] = target_colour is not None
        states[selector_index + offset] = state
    if variant and variant.layout in COMPANION_MUSIC_LAYOUTS:
        # New selectors carry neither style nor fixed colour, even without an upload.
        del states[selector_index]["music_calm"]
        del states[selector_index]["music_color"]
    first_upload = last_upload = None
    candidate_body = candidate_palette = None
    parameter_keys: tuple[str, ...] | None = None
    unknown_style = False
    if len(packets) > 1 + selector_count:
        # Earlier fragments cannot complete the companion; a final attempt may.
        companion_index = selector_index - 1 if profile.music_upload_before_selector else len(packets) - 1
        states[companion_index] = {
            spec.key: compiled[spec.profile_key]
            for spec in music_body_params_for_mode(mode_code, profile)
            if original_body is None
        }
        if original_body is None and variant and variant.supports_style:
            states[companion_index]["music_calm"] = calm
        assert variant is not None
        body = original_body if original_body is not None else prepared.body
        assert body is not None
        if original_body is not None:
            decoded = music_body_parameters(body, mode, profile=profile)
            states[companion_index].update(
                {spec.key: decoded[spec.profile_key] for spec in variant.parameters if spec.profile_key in decoded}
            )
            if variant.supports_style:
                # Unknown companion pairs must not inherit the previous effect's style.
                style = music_body_style(body, mode, profile=profile)
                unknown_style = style is None
                if style is not None:
                    states[companion_index]["music_calm"] = style
            # Retained display fields are not edit intent or geometry-dependent writes.
            parameter_keys = ()
        first_companion = 1 if profile.music_upload_before_selector else 1 + selector_count
        first_upload, last_upload = first_companion, companion_index
        candidate_body = (mode, body)
        if variant and variant.palette_bounds:
            retained = (
                music_default_palette(replace(variant, template=body))
                if original_body is not None
                else tuple(palette)
                if palette is not None
                else music_default_palette(variant)
            )
            candidate_palette = (mode, retained)
    return MusicWriteSequence(
        tuple(zip(packets, states, strict=True)),
        first_upload,
        last_upload,
        candidate_body,
        candidate_palette,
        parameter_keys,
        unknown_style,
    )


def validate_music_body(body: bytes, mode: str, *, profile: ModelProfile) -> Any:
    """Validate restored bytes structurally; authoring bounds cannot discard original companions."""
    variant = music_variant(profile, music_codebook(profile).get(mode, -1))
    if mode not in profile.music_modes or variant is None or not variant.evidence:
        raise ValueError("music body mode is unqualified")
    try:
        root = parse_music_parameters(variant, body)
        if variant.layout == "h607c_music_body" and variant.mode_code == H607cMusicWrite.MusicMode.paired:
            admitted = {music_codebook(profile)[slug] for slug in profile.music_modes} - {variant.mode_code}
            if any(
                int(zone.mode) not in admitted or not zone.len_parameters for zone in (root.body.pole, root.body.base)
            ):
                raise ValueError("music zone mode is unqualified")
        if variant.layout == "h60b0_music_body" and variant.mode_code == 130:
            if int(root.body.side.mode) not in {0, 48, 49, 51, 80, 81, 83, 114, 131} or int(
                root.body.ripple.mode
            ) not in {0, 48, 49, 114, 131}:
                raise ValueError("music source mode is unqualified")
        return root
    except (KaitaiStructError, EOFError) as error:
        raise ValueError("invalid original music body") from error


def prepare_music_body_writes(
    model: str,
    mode: str,
    sensitivity: int,
    body: bytes,
    *,
    profile: ModelProfile | None = None,
) -> MusicWriteSequence:
    """Replay a complete known body verbatim; the new selector carries only mode/sensitivity."""
    return prepare_music_profile_writes(model, mode, sensitivity, None, False, {}, profile=profile, original_body=body)


def edit_music_body(
    body: bytes,
    mode: str,
    parameters: Mapping[str, Any],
    *,
    profile: ModelProfile,
    calm: bool | None = None,
) -> bytes:
    """Overlay only requested fields on a validated original, never fill missing fields from defaults."""
    validate_music_body(body, mode, profile=profile)
    mode_code = music_codebook(profile)[mode]
    profile = retained_music_profile(profile, mode_code)
    variant = music_variant(profile, mode_code)
    assert variant is not None
    if calm is not None and (type(calm) is not bool or not variant.supports_style):
        raise ValueError("music style is unsupported or invalid")
    compiled = compile_music_parameters(parameters, mode_code, profile)
    return encode_music_parameters(
        replace(variant, template=body),
        {key: compiled[key] for key in parameters},
        palette=None,
        calm=calm,
        physical_ic_count=profile.physical_ic_count,
        preserve_companions=True,
    )


def music_body_parameters(body: bytes, mode: str, *, profile: ModelProfile) -> dict[str, int | bool | str]:
    """Read declared fields from the known body so an edit can distinguish unchanged siblings."""
    root = validate_music_body(body, mode, profile=profile)
    variant = music_variant(profile, music_codebook(profile)[mode])
    assert variant is not None
    fields = root.body if variant.layout == "h60b0_music_body" else root
    result: dict[str, int | bool | str] = {}
    # Decoding known fields does not require permission to author geometry-dependent values.
    for spec in variant.parameters:
        value = getattr(fields.tail, spec.wire_field)
        if spec.wire_field == "background":
            result[spec.profile_key] = (int(value.red) << 16) | (int(value.green) << 8) | int(value.blue)
        elif spec.kind == "switch":
            result[spec.profile_key] = bool(value)
        elif spec.kind == "select":
            if not variant.direction_values and spec.wire_field != "start_point":
                if type(value) is int and 0 <= value < len(spec.options):
                    result[spec.profile_key] = spec.options[value]
                    continue
                name = getattr(value, "name", None)
                if name in spec.options:
                    result[spec.profile_key] = name
                continue
            directions = (
                ((name, start) for name, start, _ in variant.direction_values)
                if variant.direction_values
                else (("clockwise", 0), ("counterclockwise", 2), ("two_way", 1))
            )
            for name, start in directions:
                if fields.tail.start_point == start and name in spec.options:
                    result[spec.profile_key] = name
        else:
            result[spec.profile_key] = int(value)
    return result


def music_body_style(body: bytes, mode: str, *, profile: ModelProfile) -> bool | None:
    """Only recognized companion pairs establish a style; unknown pairs stay unknown."""
    root = validate_music_body(body, mode, profile=profile)
    variant = music_variant(profile, music_codebook(profile)[mode])
    if variant is None or not variant.supports_style:
        return None
    fields = root.body if hasattr(root, "body") and hasattr(root.body, "tail") else root
    if variant.style_field is not None and variant.style_values is not None:
        value = int(getattr(fields.tail, variant.style_field))
        if value == variant.style_values[0]:
            return False
        if value == variant.style_values[1]:
            return True
        return None
    if variant.layout == "h60b0_music_body":
        from .music_protocol import H60b0MusicBody

        return {
            H60b0MusicBody.Style.calm: True,
            H60b0MusicBody.Style.dynamic: False,
        }.get(root.body.tail.style)
    if variant.layout == "h60b2_music_body":
        from .protocol_core import H60b2MusicBody

        return {H60b2MusicBody.Style.calm: True, H60b2MusicBody.Style.dynamic: False}.get(root.tail.style)
    if variant.layout == "h1771_music_body":
        return {0: True, 1: False}.get(root.tail.style)
    if hasattr(root.tail, "rhythm_speed") and root.tail.no_rhythm_speed == 10:
        return {80: False, 20: True}.get(root.tail.rhythm_speed)
    if hasattr(root.tail, "minimum_brightness"):
        return {(5, 100): False, (20, 70): True}.get((root.tail.minimum_brightness, root.tail.maximum_brightness))
    return None


def music_default_available(model: str, mode: str, *, profile: ModelProfile | None = None) -> bool:
    profile = get_profile(model) if profile is None else profile
    return _music_default_available(model, mode, profile)


@lru_cache(maxsize=256)
def _music_default_available(model: str, mode: str, profile: ModelProfile) -> bool:
    try:
        resolve_music_profile(model, mode, profile.music_sensitivity_max, None, None, {}, profile=profile)
    except ValueError:
        return False
    return True
