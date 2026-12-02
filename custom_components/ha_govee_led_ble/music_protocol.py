"""Model-specific music mode protocol metadata."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from .const import ModelProfile, get_profile
from .protocol_core import H60b2MusicBody, H705aMusicWrite, H6022MusicWrite
from .protocol_imports import load_generated_class

H1771MusicBody = load_generated_class("h1771_music_body", "H1771MusicBody")
GoveeCommon = load_generated_class("govee_common", "GoveeCommon")
H6099CommandWrite = load_generated_class("h6099_command_write", "H6099CommandWrite")
H6179CommandWrite = load_generated_class("h6179_command_write", "H6179CommandWrite")
H6181CommandWrite = load_generated_class("h6181_command_write", "H6181CommandWrite")
H6199CommandWrite = load_generated_class("h6199_command_write", "H6199CommandWrite")
H6046CommandWrite = load_generated_class("h6046_command_write", "H6046CommandWrite")
H6046MusicBody = load_generated_class("h6046_music_body", "H6046MusicBody")
H7020CommandWrite = load_generated_class("h7020_command_write", "H7020CommandWrite")
H8604MusicWrite = load_generated_class("h8604_music_write", "H8604MusicWrite")

H6076MusicBody = load_generated_class("h6076_music_body", "H6076MusicBody")
H6076MusicWrite = load_generated_class("h6076_music_write", "H6076MusicWrite")
H607cMusicWrite = load_generated_class("h607c_music_write", "H607cMusicWrite")
H7025MusicBody = load_generated_class("h7025_music_body", "H7025MusicBody")
H7025MusicWrite = load_generated_class("h7025_music_write", "H7025MusicWrite")

H6099MusicParameters = load_generated_class("h6099_music_parameters", "H6099MusicParameters")
H6097MusicParameters = load_generated_class("h6097_music_parameters", "H6097MusicParameters")
H6097MusicWrite = load_generated_class("h6097_music_write", "H6097MusicWrite")
H66a0MusicParameters = load_generated_class("h66a0_music_parameters", "H66a0MusicParameters")
H66a0MusicWrite = load_generated_class("h66a0_music_write", "H66a0MusicWrite")
H1a42MusicParameters = load_generated_class("h1a42_music_parameters", "H1a42MusicParameters")
H1a42MusicWrite = load_generated_class("h1a42_music_write", "H1a42MusicWrite")
H1ab2MusicWrite = load_generated_class("h1ab2_music_write", "H1ab2MusicWrite")
H1ab2MusicParameters = load_generated_class("h1ab2_music_parameters", "H1ab2MusicParameters")
H61f5MusicParameters = load_generated_class("h61f5_music_parameters", "H61f5MusicParameters")
H61f5MusicWrite = load_generated_class("h61f5_music_write", "H61f5MusicWrite")
MusicBody = load_generated_class("music_body", "MusicBody")
H60b0MusicBody = load_generated_class("h60b0_music_body", "H60b0MusicBody")

_H617A_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType({mode.name: int(mode) for mode in GoveeCommon.MusicMode})
_H6099_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType(
    {mode.name: int(mode) for mode in H6099CommandWrite.MusicMode}
)
_H6179_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType(
    {mode.name: int(mode) for mode in H6179CommandWrite.MusicEffect}
)
_H6076_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType(
    {mode.name: int(mode) for mode in H6076MusicWrite.MusicMode}
)
_H6199_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType(
    {mode.name: int(mode) for mode in H6199CommandWrite.MusicMode}
)
_H617A_STYLE_CODES: Final[frozenset[int]] = frozenset(
    int(mode)
    for mode in (
        GoveeCommon.MusicMode.rhythm,
        GoveeCommon.MusicMode.bloom,
        GoveeCommon.MusicMode.shiny,
    )
)
_H617A_PARAMETER_WRITE_CODES: Final[frozenset[int]] = frozenset(int(mode) for mode in MusicBody.MusicMode)
_H6099_PARAMETER_WRITE_CODES: Final[frozenset[int]] = frozenset(int(mode) for mode in H6099MusicParameters.MusicMode)
_H7020_MODE_CODES: Final[Mapping[str, int]] = MappingProxyType(
    {mode.name: int(mode) for mode in H7020CommandWrite.MusicMode}
)

MUSIC_MODE_CODES_BY_MODEL: Final[Mapping[str, Mapping[str, int]]] = MappingProxyType(
    {
        "H1771": MappingProxyType({mode.name: int(mode) for mode in H1771MusicBody.MusicMode}),
        "H6022": MappingProxyType({mode.name: int(mode) for mode in H6022MusicWrite.MusicMode}),
        "H60B0": MappingProxyType({mode.name: int(mode) for mode in H60b0MusicBody.MusicMode}),
        "H60B2": MappingProxyType({mode.name: int(mode) for mode in H60b2MusicBody.MusicMode}),
        "H617A": _H617A_MODE_CODES,
        "H6099": _H6099_MODE_CODES,
        "H8604": MappingProxyType({mode.name: int(mode) for mode in H8604MusicWrite.MusicMode}),
        "H6097": MappingProxyType({mode.name: int(mode) for mode in H6097MusicWrite.MusicMode}),
        "H66A0": MappingProxyType({mode.name: int(mode) for mode in H66a0MusicWrite.MusicMode}),
        "H1A42": MappingProxyType({mode.name: int(mode) for mode in H1a42MusicWrite.MusicMode}),
        "H1AB2": MappingProxyType({mode.name: int(mode) for mode in H1ab2MusicWrite.MusicMode}),
        "H61F5": MappingProxyType({mode.name: int(mode) for mode in H61f5MusicWrite.MusicMode}),
        "H6076": _H6076_MODE_CODES,
        "H6072": _H6076_MODE_CODES,
        "H607C": MappingProxyType({mode.name: int(mode) for mode in H607cMusicWrite.MusicMode}),
        "H7025": MappingProxyType({mode.name: int(mode) for mode in H7025MusicWrite.MusicMode}),
        "H705A": MappingProxyType({mode.name: int(mode) for mode in H705aMusicWrite.MusicMode}),
        "H6179": _H6179_MODE_CODES,
        "H6181": MappingProxyType({mode.name: int(mode) for mode in H6181CommandWrite.MusicMode}),
        "H6199": _H6199_MODE_CODES,
        "H6046": MappingProxyType({mode.name: int(mode) for mode in H6046CommandWrite.MusicMode}),
        "H7020": _H7020_MODE_CODES,
    }
)

_MUSIC_MODE_SLUGS_BY_MODEL: Final[Mapping[str, Mapping[int, str]]] = MappingProxyType(
    {
        model: MappingProxyType({code: slug for slug, code in codes.items()})
        for model, codes in MUSIC_MODE_CODES_BY_MODEL.items()
    }
)
_MUSIC_STYLE_CODES_BY_MODEL: Final[Mapping[str, frozenset[int]]] = MappingProxyType(
    {
        "H617A": _H617A_STYLE_CODES,
        "H60B0": frozenset(),
        "H60B2": frozenset(),
        "H6099": _H617A_STYLE_CODES,
        "H8604": frozenset({int(H8604MusicWrite.MusicMode.rhythm)}),
        "H6097": _H617A_STYLE_CODES,
        "H66A0": frozenset({int(H66a0MusicWrite.MusicMode.rhythm), int(H66a0MusicWrite.MusicMode.bloom)}),
        "H1A42": frozenset({int(H1a42MusicWrite.MusicMode.rhythm)}),
        "H1AB2": frozenset(
            {
                int(H1ab2MusicWrite.MusicMode.rhythm),
                int(H1ab2MusicWrite.MusicMode.bloom),
                int(H1ab2MusicWrite.MusicMode.shiny),
            }
        ),
        "H61F5": _H617A_STYLE_CODES,
        "H6076": frozenset({int(H6076MusicWrite.MusicMode.rhythm)}),
        "H6072": frozenset({int(H6076MusicWrite.MusicMode.rhythm)}),
        "H607C": frozenset(),
        "H7025": frozenset({int(H7025MusicWrite.MusicMode.rhythm)}),
        "H705A": frozenset(),
        "H6179": frozenset(),
        "H6181": frozenset({48, 49}),
        "H6199": frozenset({int(H6199CommandWrite.MusicMode.rhythm)}),
        "H6046": frozenset({int(H6046CommandWrite.MusicMode.rhythm)}),
        "H7020": frozenset(),
    }
)
_MUSIC_PARAMETER_WRITE_CODES_BY_MODEL: Final[Mapping[str, frozenset[int]]] = MappingProxyType(
    {
        "H1771": frozenset(int(mode) for mode in H1771MusicBody.MusicMode),
        "H6022": frozenset(int(mode) for mode in H6022MusicWrite.MusicMode),
        "H60B0": frozenset(int(mode) for mode in H60b0MusicBody.MusicMode),
        "H60B2": frozenset(int(mode) for mode in H60b2MusicBody.MusicMode),
        "H617A": _H617A_PARAMETER_WRITE_CODES,
        "H6099": _H6099_PARAMETER_WRITE_CODES,
        "H8604": frozenset(),
        "H6097": frozenset(int(mode) for mode in H6097MusicParameters.CompanionMode),
        "H66A0": frozenset(int(mode) for mode in H66a0MusicParameters.MusicMode),
        "H1A42": frozenset(int(mode) for mode in H1a42MusicParameters.MusicMode),
        "H1AB2": frozenset(int(mode) for mode in H1ab2MusicParameters.MusicMode),
        "H61F5": frozenset(int(mode) for mode in H61f5MusicParameters.MusicMode),
        "H6076": frozenset(int(mode) for mode in H6076MusicBody.MusicMode),
        "H6072": frozenset(int(mode) for mode in H6076MusicBody.MusicMode),
        "H607C": frozenset(int(mode) for mode in H607cMusicWrite.MusicMode),
        "H7025": frozenset(int(mode) for mode in H7025MusicBody.MusicMode),
        "H705A": frozenset(int(mode) for mode in H705aMusicWrite.MusicMode if mode.name != "energetic"),
        "H6179": frozenset(),
        "H6181": frozenset({48, 49}),
        "H6199": frozenset(),
        "H6046": frozenset(int(mode) for mode in H6046MusicBody.MusicMode),
        "H7020": frozenset(),
    }
)


def _protocol_model(
    model: str,
    *,
    profile: ModelProfile | None = None,
) -> str | None:
    """Resolve the command music codebook grammar for a profile."""
    profile = get_profile(model) if profile is None else profile
    grammar = profile.music_grammar or profile.command_grammar
    return grammar if grammar in MUSIC_MODE_CODES_BY_MODEL else None


def music_codebook(profile: ModelProfile) -> Mapping[str, int]:
    """Return the mode codebook selected by the profile's music grammar."""
    grammar = profile.music_grammar or profile.command_grammar
    codebook = MUSIC_MODE_CODES_BY_MODEL.get(grammar) if grammar is not None else None
    if codebook is None:
        raise ValueError(f"{profile.name} has no music mode codebook")
    return codebook


def music_code_for(model: str, slug: str, *, profile: ModelProfile | None = None) -> int:
    """Return the raw mode code used by a model."""
    profile = get_profile(model) if profile is None else profile
    protocol_model = _protocol_model(model, profile=profile)
    codebook = MUSIC_MODE_CODES_BY_MODEL.get(protocol_model) if protocol_model is not None else None
    if codebook is None:
        raise ValueError(f"{model} has no music mode codebook")
    if slug not in profile.music_modes:
        raise ValueError(f"{model} does not support music mode {slug!r}")
    try:
        return codebook[slug]
    except KeyError:
        raise ValueError(f"{model} does not support music mode {slug!r}") from None


def music_slug_for(
    model: str,
    code: int,
    *,
    profile: ModelProfile | None = None,
) -> str | None:
    """Return the model-specific slug for a raw command mode code."""
    protocol_model = _protocol_model(model, profile=profile)
    codebook = _MUSIC_MODE_SLUGS_BY_MODEL.get(protocol_model) if protocol_model is not None else None
    return codebook.get(code) if codebook is not None else None


def music_mode_supports_style(model: str, code: int, *, profile: ModelProfile | None = None) -> bool:
    """Return whether the mode's primary command carries Dynamic/Calm style."""
    protocol_model = _protocol_model(model, profile=profile)
    return protocol_model is not None and code in _MUSIC_STYLE_CODES_BY_MODEL.get(protocol_model, ())


LEGACY_MUSIC_MODE_SLUGS: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType(
    {
        "H60B2": MappingProxyType(
            {
                "spectrum": "stippling",
                "energetic": "colourful",
                "firefly": "luminous",
            }
        ),
        "H60B0": MappingProxyType(
            {
                "spectrum": "stippling",
                "flow": "flowing_light",
                "firefly": "luminous",
            }
        ),
        "H607C": MappingProxyType(
            {
                "native_115": "touching",
                "shiny": "luminous",
                "magic": "fantasy",
                "colour_dots": "stippling",
            }
        ),
    }
)


def canonical_music_mode_slug(model: str, slug: str) -> str:
    """Map retired per-model music slugs to their canonical slug."""
    return LEGACY_MUSIC_MODE_SLUGS.get(model, {}).get(slug, slug)


def canonical_music_template_id(model: str, template_id: str) -> str:
    """Map retired per-model ``template:music:<slug>`` identifiers to their canonical ID."""
    prefix = "template:music:"
    if not template_id.startswith(prefix):
        return template_id
    slug = template_id.removeprefix(prefix)
    return f"{prefix}{canonical_music_mode_slug(model, slug)}"


def music_mode_has_parameter_write(model: str, code: int, *, profile: ModelProfile | None = None) -> bool:
    """Return whether the mode requires a companion parameter write."""
    protocol_model = _protocol_model(model, profile=profile)
    return protocol_model is not None and code in _MUSIC_PARAMETER_WRITE_CODES_BY_MODEL.get(protocol_model, ())


__all__ = (
    "LEGACY_MUSIC_MODE_SLUGS",
    "MUSIC_MODE_CODES_BY_MODEL",
    "canonical_music_mode_slug",
    "canonical_music_template_id",
    "music_codebook",
    "music_code_for",
    "music_mode_has_parameter_write",
    "music_mode_supports_style",
    "music_slug_for",
)
