"""Saved-effect content to one runtime intent, checked against the model's Studio facts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..models.catalogue import studio
from ..models.vocab import Model
from ..protocol.writers.effect_bodies import EffectBodies, Layer, Movement
from ..runtime import intents
from .content import EffectError, integer, rgb

COMPILER_VERSION = 13


@dataclass(frozen=True)
class Compiled:
    intent: intents.Intent
    kind: str
    target_mode: str  # the colour mode the device reports once the effect runs
    code: int | None  # DIY or scene code the mode reply carries; None for music

    @property
    def signature(self) -> str:
        return f"{self.target_mode}:{self.code}"


def facts(model: Model) -> dict[str, Any]:
    data = studio(model.folder)
    if data is None:
        raise EffectError(f"{model.sku} has no Effect Studio")
    return data


def compile_content(model: Model, content: Mapping[str, Any], diy_code: int | None = None) -> Compiled:
    data = facts(model)
    catalogue = data["catalogue"]
    kind = content["kind"]
    if not any(flow["content_kind"] == kind for flow in catalogue["workflows"]):
        raise EffectError(f"{model.sku} cannot run {kind} effects")
    limits = catalogue["limits"]
    if kind in data["diy_selectors"]:
        code = data["diy_selectors"][kind] if diy_code is None else diy_code
        if not 0 <= code <= 0xFFFF:
            raise EffectError("DIY code must be an integer from 0 to 65535")
        speed = integer(content, "speed", limits["speed_min"], limits["speed_max"])
        if "segments" in content:
            return Compiled(_paint(content, catalogue, model, speed, code), kind, "diy", code)
        return Compiled(_palette(content, catalogue, speed, code), kind, "diy", code)
    if kind == "music_profile":
        return Compiled(_music(content, model, limits), kind, "music", None)
    if kind == "advanced":
        return _advanced(content, catalogue)
    raise EffectError(f"{kind} effects cannot be applied by this release")


def _paint(content: Mapping[str, Any], catalogue: Mapping[str, Any], model: Model, speed: int, code: int) -> Any:
    names = {effect["id"] for effect in catalogue["painted_effects"]}
    if content.get("effect") not in names:
        raise EffectError(f"unknown painted effect {content.get('effect')!r}")
    level = integer(content, "brightness", catalogue["limits"]["brightness_min"], catalogue["limits"]["brightness_max"])
    segments = content.get("segments")
    if not isinstance(segments, Sequence) or len(segments) != model.commands.segments:
        raise EffectError(f"painted effects need {model.commands.segments} segments")
    groups: dict[tuple[int, int, int], list[int]] = {}
    for index, colour in enumerate(segments):
        if colour is not None:
            groups.setdefault(rgb(colour, "painted segment"), []).append(index)
    background = rgb(content.get("background", [0, 0, 0]), "painted background")
    return intents.PaintDiy(
        int(EffectBodies.PaintEffect[content["effect"]]),
        speed,
        level,
        background,
        tuple((fill, tuple(indices)) for fill, indices in groups.items()),
        code,
    )


def _palette(content: Mapping[str, Any], catalogue: Mapping[str, Any], speed: int, code: int) -> Any:
    limits = catalogue["limits"]
    combined = "effects" in content
    raw = content["effects"] if combined else [content]
    if not isinstance(raw, Sequence) or not 1 <= len(raw) <= (limits["multi_max"] if combined else 1):
        raise EffectError(f"Multi must contain 1 to {limits['multi_max']} effects")
    families = {effect["family"]: effect for effect in catalogue["effects"]}
    pairs = []
    for pair in raw:
        family = families.get(pair.get("family"))
        variants = {variation["variant"] for variation in family["variations"]} if family else set()
        if family is None or pair.get("variant") not in variants or (combined and not family["supports_multi"]):
            raise EffectError(f"effect {pair.get('family')}/{pair.get('variant')} is not in the catalogue")
        pairs.append((family["family"], int(pair["variant"])))
    palette = content.get("palette")
    maximum = min((families[f].get("palette_max", limits["palette_max"]) for f, _v in pairs), default=0)
    if not isinstance(palette, Sequence) or not limits["palette_min"] <= len(palette) <= maximum:
        raise EffectError(f"palette must contain {limits['palette_min']} to {maximum} colours")
    colours = tuple(rgb(colour, "palette colour") for colour in palette)
    return intents.PaletteDiy(tuple(pairs), speed, colours, combined, code)


def _music(content: Mapping[str, Any], model: Model, limits: Mapping[str, Any]) -> Any:
    if model.music is None or content.get("mode") not in {mode.slug for mode in model.music.modes}:
        raise EffectError(f"unknown music mode {content.get('mode')!r}")
    sensitivity = integer(content, "sensitivity", limits["music_sensitivity_min"], limits["music_sensitivity_max"])
    # shortcut: only the default companion body is built; edited music parameters need the music body writer.
    if content.get("parameters") or content.get("colour") is not None or content.get("palette") or content.get("zones"):
        raise EffectError("edited music settings cannot be applied by this release")
    return intents.MusicIntent(content["mode"], sensitivity)


def _advanced(content: Mapping[str, Any], catalogue: Mapping[str, Any]) -> Compiled:
    codes = {t["content"].get("native_diy") for t in catalogue["templates"] if t["content"]["kind"] == "advanced"}
    code = content.get("native_diy")
    if code is None or code not in codes:
        raise EffectError("advanced effects need one of the model's DIY scene codes")
    layers = content.get("layers")
    if not isinstance(layers, Sequence) or not layers:
        raise EffectError("advanced effects need layers")
    return Compiled(intents.LayeredEffect(tuple(_layer(layer) for layer in layers), code), "advanced", "scene", code)


def _byte(raw: Mapping[str, Any], key: str, high: int = 0xFF) -> int:
    return integer(raw, key, 0, high)


def _layer(raw: Mapping[str, Any]) -> Layer:
    try:
        area, selection, distribution = raw["area"], raw["selection"], raw["distribution"]
        flags = (0x02 if raw["brightness_gradient"] is True else 0) | (_byte(raw, "unknown_flags") & 0xFD)
        method = _byte(distribution, "method", 0x0F) | distribution.get("extensions", 0)
        return Layer(
            applied_area=_byte(area, "width_tenths", 10) << 4 | _byte(area, "start_tenths", 0x0F),
            select_type=_byte(selection, "type", 3),
            select_params=(_byte(selection, "param_1"), _byte(selection, "param_2")),
            layer_flags=flags,
            brightness=tuple(
                (
                    _byte(p, "scope_high"),
                    _byte(p, "scope_low"),
                    _byte(p, "order", 3),
                    _byte(p, "change_speed"),
                    _byte(p, "brightest_retention"),
                    _byte(p, "darkest_retention"),
                )
                for p in raw["brightness_patterns"]
            ),
            direction_distribution=(0x80 if distribution["backwards"] is True else 0) | method,
            colour_speed=_byte(raw, "colour_speed"),
            colour_retention=_byte(raw, "colour_retention"),
            palette=tuple(rgb(colour, "layer colour") for colour in raw["palette"]),
            movements=(_movement(raw["selected_movement"]), _movement(raw["overall_movement"])),
            priority=_byte(raw, "priority"),
            excess=bytes.fromhex(raw["excess"]),
        )
    except (KeyError, TypeError, ValueError) as err:
        raise EffectError(f"advanced layer is invalid: {err}") from err


def _movement(raw: Mapping[str, Any]) -> Movement:
    packed = (
        (0x10 if raw["enabled"] is True else 0)
        | (0x04 if raw["enter_exit"] is True else 0)
        | _byte(raw, "direction", 3)
        | (_byte(raw, "unknown_flags") & 0xE8)
    )
    return Movement(packed, _byte(raw, "distance"), _byte(raw, "speed"))
