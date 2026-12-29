"""Plan complete group scene assignments and readback."""

from ...models.catalogue import Scene
from ...models.product import Resolved
from .effects import saved_upload
from .requests import SceneGroups, SetSceneGroupLayout

_SIGNED_CODE_LIMIT = 32768


def _scenes(model: Resolved, intent: SceneGroups) -> tuple[Scene, ...]:
    if model.scene_grouping is None or model.scenes is None:
        raise ValueError(f"{model.sku} does not support scene groups")
    if not 1 <= len(model.scene_groups) <= model.scene_grouping.most:
        raise ValueError("scene groups require a fresh layout")
    if len(intent.keys) != len(model.scene_groups):
        raise ValueError("assign one scene to every observed group")
    found = []
    keys_by_code: dict[int, str] = {}
    for key in intent.keys:
        scene = model.scenes.by_name.get(key)
        if scene is None or not model.scenes.accepts_group(scene):
            raise ValueError(f"{model.sku} has no group scene {key!r}")
        if keys_by_code.setdefault(scene.code, key) != key:
            raise ValueError("multiple scenes share a group scene code")
        found.append(scene)
    return tuple(found)


def _reported_code(scene: Scene) -> int:
    """Group replies use signed codes; the catalogue and assignments use unsigned codes."""
    return scene.code if scene.code < _SIGNED_CODE_LIMIT else scene.code - 2 * _SIGNED_CODE_LIMIT


def group_codes(model: Resolved, intent: SceneGroups) -> tuple[int, ...]:
    codes = tuple(_reported_code(scene) for scene in _scenes(model, intent))
    assert model.scene_grouping is not None
    return codes + (0,) * (model.scene_grouping.most - len(codes))


def resumed_groups(model: Resolved, codes: object) -> SceneGroups | None:
    catalogue = model.scenes
    count = len(model.scene_groups)
    if model.scene_grouping is None or catalogue is None or not count or not isinstance(codes, tuple):
        return None
    if len(codes) != model.scene_grouping.most or any(codes[count:]):
        return None
    keys = []
    for code in codes[:count]:
        candidates = [
            key
            for key, scene in catalogue.by_name.items()
            if _reported_code(scene) == code and catalogue.accepts_group(scene)
        ]
        if len(candidates) != 1:
            return None
        keys.extend(candidates)
    return SceneGroups(tuple(keys))


def scene_group_frames(model: Resolved, intent: SceneGroups) -> list[bytes]:
    selected = _scenes(model, intent)
    assert model.scenes is not None and model.scene_grouping is not None
    masks: dict[int, int] = {}
    entries: dict[int, Scene] = {}
    for index, scene in enumerate(selected):
        masks[scene.code] = masks.get(scene.code, 0) | (1 << index)
        entries[scene.code] = scene
    saved = dict(zip(intent.keys, intent.saved, strict=False))
    keys = {scene.code: key for scene, key in zip(selected, intent.keys, strict=True)}
    frames = []
    for code, mask in masks.items():
        scene = entries[code]
        _scene, upload = saved_upload(model, keys[code], saved.get(keys[code]))
        frames.extend(model.scene_grouping.assign(mask, scene, upload.body if upload else b""))
    return [*frames, model.scene_grouping.start(len(selected))]


def scene_group_layout_frames(model: Resolved, intent: SetSceneGroupLayout) -> list[bytes]:
    if model.scene_grouping is None:
        raise ValueError(f"{model.sku} does not support scene groups")
    current = model.scene_groups
    if not current:
        raise ValueError("scene groups require a fresh layout")
    if intent.expected != current:
        raise ValueError("scene group layout changed; reload it")
    groups = intent.groups
    if not 1 <= len(groups) <= model.scene_grouping.most:
        raise ValueError(f"use between 1 and {model.scene_grouping.most} scene groups")
    for length, reversed_ in groups:
        if type(length) is not int or length < model.scene_grouping.fewest_lights or type(reversed_) is not bool:
            raise ValueError(
                f"each scene group needs a direction and at least {model.scene_grouping.fewest_lights} light(s)"
            )
    total = sum(length for length, _reversed in current)
    if sum(length for length, _reversed in groups) != total:
        raise ValueError(f"scene groups must cover all {total} lights")
    return model.scene_grouping.arrange(groups)
