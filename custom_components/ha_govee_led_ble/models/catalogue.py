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

from ..protocol.writers.effect_bodies import SpeedPage

if TYPE_CHECKING:
    from .vocab import Model

MODELS_DIR = Path(__file__).parent


class SceneType(IntEnum):
    """What a catalogue scene uploads before its selector."""

    PLAIN = 0  # nothing
    PALETTE = 1
    LAYERED = 2
    NATIVE = 5


@dataclass(frozen=True)
class Scene:
    label: str  # the name users see, as the catalogue spells it
    code: int
    scene_type: SceneType
    param: bytes
    scene_format: int = 0  # the catalogue calls it "command_version"
    native_family: int | None = None
    template: tuple[int, int] | None = None
    speed_default: int | None = None
    speed_pages: tuple[SpeedPage, ...] = ()
    native_speeds: tuple[tuple[int, ...], ...] = ()

    @property
    def speed_options(self) -> int:
        """How many speed options the scene offers: its longest list of per-option values."""
        lists = [v for p in self.speed_pages for v in (p.move_in, p.move_all, p.colour_speed)]
        lists += [values for p in self.speed_pages for _block, values in p.brightness]
        return max(map(len, [*lists, self.native_speeds]))

    def runs_with(self, scene_formats: frozenset[int]) -> bool:
        """Whether a lamp taking these layered scene formats can run this scene; other scenes have only format 0."""
        return self.scene_format in (scene_formats if self.scene_type is SceneType.LAYERED else {0})


def _pages(speed: dict[str, Any]) -> tuple[SpeedPage, ...]:
    if set(speed) == {"default_index", "layer_speeds"}:
        return ()
    if set(speed) != {"default_index", "pages"}:
        raise ValueError(f"unsupported scene speed shape {sorted(speed)}")
    return tuple(
        SpeedPage(
            page=page["page"],
            move_in=tuple(page.get("move_in", ())),
            move_all=tuple(page.get("move_all", ())),
            colour_speed=tuple(page.get("colour_speed", ())),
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
        out[key] = Scene(
            label=name,
            code=effect["code"],
            scene_type=SceneType(effect["scene_type"]),
            param=base64.b64decode(effect.get("param", ""), validate=True),
            scene_format=effect.get("command_version", 0),
            native_family=effect["diy_effect_codes"][0] if len(effect.get("diy_effect_codes", ())) == 1 else None,
            template=(effect["scene_id"], effect["effect_id"]),
            speed_default=None if speed is None else speed["default_index"],
            speed_pages=() if speed is None else _pages(speed),
            native_speeds=() if speed is None else tuple(tuple(row) for row in speed.get("layer_speeds", ())),
        )
    return out


def warm_scenes(model: Model) -> None:
    """Read every scene catalogue a configured model can resolve, in a worker thread."""
    folders = {model.folder}
    if model.scenes is not None:
        folders.add(model.scenes.catalogue)
    for rule in model.rules:
        for outcome in (*(case.then for case in rule.cases), rule.otherwise):
            scene_axis = outcome.get("scenes")
            catalogue = outcome.get("scenes.catalogue")
            folders.update(
                value for value in (catalogue, getattr(scene_axis, "catalogue", None)) if isinstance(value, str)
            )
    for folder in folders:
        if (MODELS_DIR / folder / "scenes.json").is_file():
            scenes(folder)
