"""Scene catalogue loading, keyed by the selector names users see."""

from __future__ import annotations

import base64
import json
from collections import Counter
from dataclasses import dataclass
from enum import IntEnum
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..protocol.writers.effect_bodies import SpeedPage, is_ripple_scene

if TYPE_CHECKING:
    from .vocab import Model

MODELS_DIR = Path(__file__).parent
CHROMATIC_SPEED_FAMILIES = frozenset({891, 894, 895})
_BYTE_MAX = 0xFF


class SceneType(IntEnum):
    """What a catalogue scene uploads before its selector."""

    PLAIN = 0  # nothing
    PALETTE = 1
    LAYERED = 2
    GRAFFITI = 3
    NATIVE = 5
    COMPOSE = 6


class SceneOperation(IntEnum):
    """The catalogue distinguishes layered formats before it counts graffiti."""

    PLAIN = SceneType.PLAIN
    PALETTE = SceneType.PALETTE
    LAYERED_ORIGINAL = SceneType.LAYERED
    LAYERED_VERSIONED = 3
    GRAFFITI = 4
    NATIVE = SceneType.NATIVE
    COMPOSE = SceneType.COMPOSE


@dataclass(frozen=True)
class Scene:
    label: str
    code: int
    scene_type: SceneType
    param: bytes
    scene_format: int = 0  # the catalogue calls it "command_version"
    native_family: int | None = None
    template: tuple[int, int] | None = None
    speed_default: int | None = None
    speed_pages: tuple[SpeedPage, ...] = ()
    native_speeds: tuple[tuple[int, ...], ...] = ()
    projector_speeds: tuple[tuple[tuple[int, ...], ...], ...] = ()
    speed_range: tuple[int, int] | None = None

    def accepts_speed(self, value: object) -> bool:
        low, high = self.speed_range or (0, self.speed_options - 1)
        return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high

    @property
    def speed_options(self) -> int:
        """How many speed options the scene offers: its longest list of per-option values."""
        lists = [
            v for p in self.speed_pages for v in (p.move_in, p.move_all, p.colour_speed, p.ripple_move, p.ripple_colour)
        ]
        lists += [values for p in self.speed_pages for _block, values in p.brightness]
        return max(map(len, [*lists, self.native_speeds, self.projector_speeds]))

    @property
    def ripple(self) -> bool:
        return is_ripple_scene(self.param)

    @property
    def operation(self) -> SceneOperation:
        """Catalogue operation used by lamps that filter by operation rather than command version."""
        if self.scene_type is SceneType.LAYERED and self.scene_format:
            return SceneOperation.LAYERED_VERSIONED
        if self.scene_type is SceneType.GRAFFITI:
            return SceneOperation.GRAFFITI
        return SceneOperation(self.scene_type)


def speed_pages(speed: dict[str, Any]) -> tuple[SpeedPage, ...]:
    if set(speed) in ({"default_index", "layer_speeds"}, {"default_index", "projector_speeds"}):
        return ()
    if set(speed) != {"default_index", "pages"}:
        raise ValueError(f"unsupported scene speed shape {sorted(speed)}")
    return tuple(
        SpeedPage(
            page=page["page"],
            move_in=tuple(page.get("move_in", ())),
            move_all=tuple(page.get("move_all", ())),
            colour_speed=tuple(page.get("colour_speed", ())),
            ripple_move=tuple(page.get("ripple_move", ())),
            ripple_colour=tuple(page.get("ripple_colour", ())),
            brightness=tuple((b["block"], tuple(b["values"])) for b in page.get("brightness", ())),
        )
        for page in speed["pages"]
    )


@cache
def raw_catalogue(catalogue: str) -> dict[str, Any]:
    """A model folder's scenes.json as stored; read once (setup warms it in the executor)."""
    data: dict[str, Any] = json.loads((MODELS_DIR / catalogue / "scenes.json").read_text(encoding="utf-8"))
    return data


@cache
def scenes(catalogue: str) -> dict[str, Scene]:
    data = raw_catalogue(catalogue)
    if data.get("schema_version") != 1 or data.get("sku") != catalogue.upper():
        raise ValueError(f"invalid scene catalogue {catalogue}")
    categories = {category["id"]: category["name"] for category in data["categories"]}
    names = [
        effect["name"] if not effect.get("variant") else f"{effect['name']}-{effect['variant']}"
        for effect in data["effects"]
    ]
    keys = [" ".join(name.split()).casefold() for name in names]
    shared = {key for key, count in Counter(keys).items() if count > 1}
    in_category = Counter((key, effect["category_id"]) for key, effect in zip(keys, data["effects"], strict=True))
    out: dict[str, Scene] = {}
    for effect, plain_name, plain_key in zip(data["effects"], names, keys, strict=True):
        name, key = plain_name, plain_key
        if key in shared:  # a name several scenes share is qualified by category, then by its ids
            qualifier = categories[effect["category_id"]]
            if in_category[key, effect["category_id"]] > 1:
                qualifier = f"{qualifier}, {effect['scene_id']}:{effect['effect_id']}"
            name, key = f"{name} [{qualifier}]", f"{key} [{qualifier.casefold()}]"
        if key in out:
            raise ValueError(f"duplicate scene name {key!r} in {catalogue}")
        speed = effect.get("speed")
        ranged = speed is not None and set(speed) == {"minimum", "maximum", "default"}
        if ranged and (
            effect.get("diy_effect_codes") != [693]
            or effect["scene_type"] != SceneType.NATIVE
            or not all(type(n) is int for n in speed.values())
            or not 0 <= speed["minimum"] <= speed["default"] <= speed["maximum"] <= _BYTE_MAX
        ):
            raise ValueError("invalid matrix speed metadata")
        out[key] = Scene(
            label=name,
            code=effect["code"],
            scene_type=SceneType(effect["scene_type"]),
            param=base64.b64decode(effect.get("param", ""), validate=True),
            scene_format=effect.get("command_version", 0),
            native_family=effect["diy_effect_codes"][0] if len(effect.get("diy_effect_codes", ())) == 1 else None,
            template=(effect["scene_id"], effect["effect_id"]),
            speed_default=None if speed is None else speed["default" if ranged else "default_index"],
            speed_pages=() if speed is None or ranged else speed_pages(speed),
            speed_range=(speed["minimum"], speed["maximum"]) if ranged else None,
            native_speeds=() if speed is None else tuple(tuple(row) for row in speed.get("layer_speeds", ())),
            projector_speeds=tuple(
                tuple((*layer["aurora"], *layer["stars"]) for layer in option)
                for option in (speed or {}).get("projector_speeds", ())
            ),
        )
    return out


def warm_scenes(model: Model) -> None:
    """Read every scene catalogue a configured model can resolve, in a worker thread."""
    from .vocab import Scenes  # noqa: PLC0415 - model vocabulary imports the catalogue.

    folders = {model.folder}
    if model.scenes is not None:
        folders.add(model.scenes.catalogue)
    for rule in model.rules:
        for outcome in (*(case.then for case in rule.cases), rule.otherwise):
            if isinstance(outcome.scenes, Scenes):
                folders.add(outcome.scenes.catalogue)
    for folder in folders:
        if (MODELS_DIR / folder / "scenes.json").is_file():
            scenes(folder)
