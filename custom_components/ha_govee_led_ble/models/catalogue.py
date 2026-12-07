"""Scene catalogue loading, keyed by the selector names users see."""

import base64
import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import cache
from pathlib import Path
from typing import Any

from ..protocol.writers.effect_bodies import SpeedPage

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


@dataclass(frozen=True)
class Catalogue:
    """The scenes a lamp runs by name: its own catalogue's, then those it accepts from another model's."""

    scenes: Mapping[str, Scene]
    aliases: Mapping[str, str]  # another catalogue's name for one of these scenes, to that scene's name
    former: Mapping[str, tuple[str, ...]]  # each scene's names and labels in the other catalogue, where they differ

    def find(self, key: str) -> tuple[str, Scene] | None:
        """A scene by its own name or the other catalogue's."""
        key = self.aliases.get(key, key)
        scene = self.scenes.get(key)
        return None if scene is None else (key, scene)


@cache
def catalogue(own: str, compatible: str | None = None) -> Catalogue:
    """A model's own scenes, accepting the compatible catalogue's names too: a scene of the same name is the same
    scene; another is the own scene with its body (or, when no body matches, its type and code) when exactly one
    matches; any other runs as the compatible catalogue has it."""
    mine = scenes(own)
    merged, aliases = dict(mine), {}
    former: dict[str, tuple[str, ...]] = {}
    for key, old in scenes(compatible).items() if compatible is not None else ():
        if key in mine:
            continue
        same = [k for k, s in mine.items() if old.param and (s.scene_type, s.param) == (old.scene_type, old.param)]
        same = same or [k for k, s in mine.items() if (s.scene_type, s.code) == (old.scene_type, old.code)]
        if len(same) == 1:
            aliases[key] = same[0]
            former[same[0]] = (*former.get(same[0], ()), key, old.label)
        else:
            merged[key] = old
    return Catalogue(merged, aliases, former)


@cache
def studio(folder: str) -> dict[str, Any] | None:
    """A model's Effect Studio facts (models/<folder>/studio.json): catalogue, workflows and DIY selectors."""
    path = MODELS_DIR / folder / "studio.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
