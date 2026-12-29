"""Catalogue scene selection and upload support."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from ..protocol.transport import Upload
from ..protocol.writers.effect_bodies import SpeedPage
from .catalogue import Scene, SceneOperation, SceneType, scenes

if TYPE_CHECKING:
    from .product import Observation

RGB_SCENE_OPERATIONS = frozenset({SceneOperation.PLAIN, SceneOperation.PALETTE})
FORMAT_ZERO_LAYERED_OPERATIONS = RGB_SCENE_OPERATIONS | {SceneOperation.LAYERED_FORMAT_ZERO}
ALL_LAYERED_OPERATIONS = FORMAT_ZERO_LAYERED_OPERATIONS | {SceneOperation.LAYERED_FORMAT_NONZERO}


@dataclass(frozen=True, kw_only=True)
class SceneRoute:
    scene_formats: frozenset[int]  # scene formats the lamp accepts for type-2 catalogue scenes
    uploads: bool  # it takes scene uploads, which every other scene needs
    selects_every_scene: bool  # without uploads, every catalogue scene is chosen by its code alone
    operations: frozenset[SceneOperation] | None = None
    native_upload: Callable[[bytes], Upload] | None = None
    native_speeds: Callable[[bytes, Any], bytes] | None = None  # takes the catalogue's own speed option
    # The lamp's own upload of a composed scene and its speed option.
    compose: Callable[[bytes, Sequence[SpeedPage], int | None], Upload] | None = None
    start: Callable[[int], bytes] | None = None  # the lamp's own command to start a scene by its code
    confirm_start: bool  # the lamp must accept the upload before it is asked to start
    before_write_interval: float | None = None  # seconds before each write of a scene request

    @classmethod
    def of(cls, operations: frozenset[SceneOperation]) -> SceneRoute:
        """The lamp uploads the scenes needing these operations."""
        return cls(
            scene_formats=frozenset(),
            uploads=True,
            selects_every_scene=False,
            operations=operations,
            confirm_start=False,
        )

    def with_before_write_interval(self, seconds: float) -> SceneRoute:
        return replace(self, before_write_interval=seconds)


@dataclass(frozen=True)
class Scenes(SceneRoute):
    catalogue: str
    selector_codes: frozenset[int] = frozenset()
    confirm: Observation = field(kw_only=True)
    names: tuple[tuple[int, str], ...] = ()  # what a short list calls the scenes it lists
    speed_names: tuple[tuple[str, ...], ...] = field(kw_only=True)  # what a scene's speeds are called, per count

    def speed_labels(self, count: int) -> list[str]:
        """The lamp's names for that many speeds; speeds it does not name are numbered."""
        named = next((names for names in self.speed_names if len(names) == count), None)
        return list(named) if named else [f"Speed {index}" for index in range(1, count + 1)]

    @property
    def by_name(self) -> Mapping[str, Scene]:
        catalogue = scenes(self.catalogue)
        if not self.names:
            return catalogue
        called = {code: name for code, name in self.names if code in self.selector_codes}
        listed: dict[str, Scene] = {}
        for key, scene in catalogue.items():
            if (name := called.get(scene.code)) is None:
                listed[key] = scene
            else:
                listed[name.casefold()] = replace(scene, label=name)
        return listed

    def by_selector(self, scene: Scene) -> bool:
        return self.selects_every_scene or scene.scene_type is SceneType.PLAIN or scene.code in self.selector_codes

    def accepts_group(self, scene: Scene) -> bool:
        return (
            scene.code > 0
            and self.accepts(scene)
            and (
                self.by_selector(scene)
                or (bool(scene.param) and scene.scene_type in {SceneType.PALETTE, SceneType.LAYERED})
            )
        )

    def accepts(self, scene: Scene) -> bool:
        if not self.uploads:
            if self.selector_codes:
                return scene.code in self.selector_codes
            return self.selects_every_scene or scene.scene_type is SceneType.PLAIN
        if self.operations is not None:
            return scene.operation in self.operations
        return scene.scene_type is not SceneType.LAYERED or scene.scene_format in self.scene_formats


@dataclass(frozen=True, slots=True)
class SceneMenu:
    catalogue: str
    codes: frozenset[int] = frozenset()
    names: tuple[tuple[int, str], ...] = ()

    def only(self, *codes: int, names: tuple[tuple[int, str], ...] = ()) -> SceneMenu:
        return replace(self, codes=frozenset(codes), names=names)


class SceneRoutes:
    select_scene = SceneRoute(scene_formats=frozenset(), uploads=False, selects_every_scene=False, confirm_start=False)
    select_any_scene = SceneRoute(
        scene_formats=frozenset(), uploads=False, selects_every_scene=True, confirm_start=False
    )
    select_or_upload = SceneRoute(
        scene_formats=frozenset({0, 1}), uploads=True, selects_every_scene=False, confirm_start=False
    )
    select_or_upload_palette = SceneRoute.of(RGB_SCENE_OPERATIONS)

    @staticmethod
    def layered_scenes(*, any_scene_format: bool) -> SceneRoute:
        return SceneRoute.of(ALL_LAYERED_OPERATIONS if any_scene_format else FORMAT_ZERO_LAYERED_OPERATIONS)


def bind_scenes(
    menu: SceneMenu,
    route: SceneRoute,
    *,
    local: tuple[int, ...] = (),
    speed_names: tuple[tuple[str, ...], ...],
    confirm: Observation,
) -> Scenes:
    return Scenes(
        menu.catalogue,
        menu.codes or frozenset(local),
        menu.names,
        confirm=confirm,
        speed_names=speed_names,
        scene_formats=route.scene_formats,
        uploads=route.uploads,
        selects_every_scene=route.selects_every_scene,
        operations=route.operations,
        native_upload=route.native_upload,
        native_speeds=route.native_speeds,
        compose=route.compose,
        start=route.start,
        confirm_start=route.confirm_start,
        before_write_interval=route.before_write_interval,
    )
