"""Catalogue scene selection and upload support."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from ..protocol.writers.effect_bodies import curtain_scene, matrix_scene
from .catalogue import Scene, SceneOperation, SceneType, scenes

RGB_LOCAL_SCENES = frozenset({0, 1, 4, 5, 7, 8, 9, 15})
RGBIC_LOCAL_SCENES = RGB_LOCAL_SCENES | {10, 16, 21, 22}
RGB_SCENE_OPERATIONS = frozenset({SceneOperation.PLAIN, SceneOperation.PALETTE})
operations_with_layered_format_zero = RGB_SCENE_OPERATIONS | {SceneOperation.LAYERED_ORIGINAL}
operations_with_all_layered_formats = operations_with_layered_format_zero | {SceneOperation.LAYERED_VERSIONED}


@dataclass(frozen=True, kw_only=True)
class SceneRoute:
    scene_formats: frozenset[int] = frozenset({0})  # scene formats the lamp accepts for type-2 catalogue scenes
    uploads: bool = True  # it takes scene uploads, which every other scene needs
    operations: frozenset[SceneOperation] | None = None
    native_upload: Callable[[bytes], list[bytes]] | None = None
    native_speeds: Callable[[bytes, tuple[tuple[int, ...], ...]], bytes] | None = None
    confirm_start: bool = False  # the lamp must accept the upload before it is asked to start


@dataclass(frozen=True)
class Scenes(SceneRoute):
    catalogue: str
    selector_codes: frozenset[int] = frozenset()

    @property
    def by_name(self) -> Mapping[str, Scene]:
        return scenes(self.catalogue)

    def by_selector(self, scene: Scene) -> bool:
        return scene.scene_type is SceneType.PLAIN or scene.code in self.selector_codes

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
            return scene.code in self.selector_codes if self.selector_codes else scene.scene_type is SceneType.PLAIN
        if self.operations is not None:
            return scene.operation in self.operations
        if scene.scene_type is SceneType.PLAIN:
            return scene.scene_format in {0, 1}
        if scene.scene_type is SceneType.GRAFFITI:
            return True
        return scene.scene_format in (self.scene_formats if scene.scene_type is SceneType.LAYERED else {0})


@dataclass(frozen=True, slots=True)
class SceneMenu:
    catalogue: str
    codes: frozenset[int] = frozenset()

    def only(self, *codes: int) -> SceneMenu:
        return replace(self, codes=frozenset(codes))


class SceneRoutes:
    select_scene = SceneRoute(uploads=False)
    select_or_upload = SceneRoute(scene_formats=frozenset({0, 1}))
    select_or_upload_palette = SceneRoute(operations=RGB_SCENE_OPERATIONS)
    select_or_compose = SceneRoute(operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}))
    curtain_scene = SceneRoute(operations=RGB_SCENE_OPERATIONS | {SceneOperation.NATIVE}, native_upload=curtain_scene)
    matrix_scene = SceneRoute(
        operations=operations_with_all_layered_formats | {SceneOperation.NATIVE}, native_upload=matrix_scene
    )

    @staticmethod
    def own_scene(
        upload: Callable[[bytes], list[bytes]],
        *,
        speeds: Callable[[bytes, tuple[tuple[int, ...], ...]], bytes],
        confirm_start: bool = False,
    ) -> SceneRoute:
        return SceneRoute(
            operations=frozenset({SceneOperation.PLAIN, SceneOperation.NATIVE}),
            native_upload=upload,
            native_speeds=speeds,
            confirm_start=confirm_start,
        )

    @staticmethod
    def layered_scenes(*, versioned: bool) -> SceneRoute:
        return SceneRoute(
            operations=operations_with_all_layered_formats if versioned else operations_with_layered_format_zero
        )


def bind_scenes(menu: SceneMenu, route: SceneRoute, *, local: tuple[int, ...] = ()) -> Scenes:
    return Scenes(
        menu.catalogue,
        menu.codes or frozenset(local),
        scene_formats=route.scene_formats,
        uploads=route.uploads,
        operations=route.operations,
        native_upload=route.native_upload,
        native_speeds=route.native_speeds,
        confirm_start=route.confirm_start,
    )
