"""Catalogue scene selection and upload support."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .catalogue import Scene, SceneOperation, SceneType, scenes

RGB_LOCAL_SCENES = frozenset({0, 1, 4, 5, 7, 8, 9, 15})
RGBIC_LOCAL_SCENES = RGB_LOCAL_SCENES | {10, 16, 21, 22}
RGB_SCENE_OPERATIONS = frozenset({SceneOperation.PLAIN, SceneOperation.PALETTE})
operations_with_layered_format_zero = RGB_SCENE_OPERATIONS | {SceneOperation.LAYERED_ORIGINAL}
operations_with_all_layered_formats = operations_with_layered_format_zero | {SceneOperation.LAYERED_VERSIONED}


@dataclass(frozen=True)
class Scenes:
    catalogue: str  # the model folder whose scenes.json this is: normally the model's own
    scene_formats: frozenset[int] = frozenset({0})  # scene formats the lamp accepts for type-2 catalogue scenes
    selector_codes: frozenset[int] = frozenset()  # built-in scenes it runs by their selector alone, uploading nothing
    uploads: bool = True  # it takes scene uploads, which every other scene needs
    operations: frozenset[SceneOperation] | None = None
    native_upload: Callable[[bytes], list[bytes]] | None = None
    projector_activation: bool = False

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
        if not self.uploads and scene.code not in self.selector_codes:
            return False
        if self.operations is not None:
            return scene.operation in self.operations
        if scene.scene_type is SceneType.GRAFFITI:
            return True
        return scene.scene_format in (self.scene_formats if scene.scene_type is SceneType.LAYERED else {0})
