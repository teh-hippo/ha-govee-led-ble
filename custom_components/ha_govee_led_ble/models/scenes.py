"""Catalogue scene selection and upload support."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING, Any, Final, Literal

from ..protocol.transport import Upload
from ..protocol.writers.effect_bodies import SpeedPage
from ..protocol.writers.recolour import Recolour
from .catalogue import Scene, SceneOperation, SceneType, scenes

if TYPE_CHECKING:
    from .product import Observation
    from .upload_terms import LayeredReply

RGB_SCENE_OPERATIONS = frozenset({SceneOperation.PLAIN, SceneOperation.PALETTE})
FORMAT_ZERO_LAYERED_OPERATIONS = RGB_SCENE_OPERATIONS | {SceneOperation.LAYERED_FORMAT_ZERO}
ALL_LAYERED_OPERATIONS = FORMAT_ZERO_LAYERED_OPERATIONS | {SceneOperation.LAYERED_FORMAT_NONZERO}
EVERY_SCENE_OPERATION = frozenset(SceneOperation)
ANY_FORMAT: Final = "any"  # layered scenes of every format


@dataclass(frozen=True, kw_only=True)
class SceneColours:
    """The colour shift a lamp offers on its catalogue scenes, and how each kind of scene body takes it."""

    offsets: range  # the hue turns offered, in degrees
    start: int  # the turn a scene runs at until another is chosen
    # native scenes state theirs with their family
    by_type: Mapping[SceneType, Recolour] = field(hash=False)


@dataclass(frozen=True, kw_only=True)
class SceneRoute:
    scene_formats: frozenset[int] | Literal["any"]  # the layered scene formats the lamp accepts
    uploads: bool  # it takes scene uploads, which every other scene needs
    selects_every_scene: bool  # without uploads, every catalogue scene is chosen by its code alone
    operations: frozenset[SceneOperation]  # the kinds of catalogue scene it takes
    native_upload: Callable[[bytes], Upload] | None = None
    native_speeds: Callable[[bytes, Any], bytes] | None = None  # takes the catalogue's own speed option
    # by family, for native scenes the lamp uploads itself
    native_recolour: Mapping[int, Recolour] | None = field(default=None, hash=False)
    recolouring: SceneColours | None = None
    # The fewest and most colours an edited palette scene may hold, as the lamp's own do; None: it has no such scenes.
    # A scene that holds a colour in each step keeps its number of steps.
    palette_colours: tuple[int, int] | None
    # The lamp's own upload of a composed scene and its speed option.
    compose: Callable[[bytes, Sequence[SpeedPage], int | None], Upload] | None = None
    confirm_start: bool  # the lamp must accept the upload before it is asked to start
    upload_reply: LayeredReply | None = field(kw_only=True)  # the acknowledgement of its uploads; None: it takes none
    before_write_interval: float  # seconds before each write of a scene request

    def with_recolouring(self, recolouring: SceneColours) -> SceneRoute:
        return replace(self, recolouring=recolouring)


@dataclass(frozen=True)
class SceneOffer(SceneRoute):
    """What a lamp declares about its scenes; it cannot say whose they are."""

    selector_codes: frozenset[int] = frozenset()
    confirm: Observation = field(kw_only=True)
    names: tuple[tuple[int, str], ...] = ()  # what a short list calls the scenes it lists
    speed_names: tuple[tuple[str, ...], ...] = field(kw_only=True)  # what a scene's speeds are called, per count
    start: Callable[[int], bytes] = field(kw_only=True)  # starts a catalogue scene by its code
    # starts a scene the user edited; None: edited scenes are not offered
    edited_start: Callable[[int], bytes] | None = field(kw_only=True)

    def __post_init__(self) -> None:
        composes = self.uploads and SceneOperation.COMPOSE in self.operations
        if composes and self.compose is None:
            raise ValueError("scenes that are composed need their composing upload")
        if len({len(names) for names in self.speed_names}) != len(self.speed_names):
            raise ValueError("scene speeds are named once per count")

    def speed_labels(self, count: int) -> list[str]:
        """The lamp's names for that many speeds."""
        named = next((names for names in self.speed_names if len(names) == count), None)
        if named is None:
            raise ValueError(f"the lamp does not name {count} scene speeds")
        return list(named)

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
        if not self.uploads and self.selector_codes:
            return scene.code in self.selector_codes
        if scene.operation not in self.operations:
            return False
        formats = self.scene_formats
        return scene.scene_type is not SceneType.LAYERED or formats == ANY_FORMAT or scene.scene_format in formats

    def from_folder(self, folder: str) -> Scenes:
        return Scenes(**{each.name: getattr(self, each.name) for each in fields(SceneOffer)}, catalogue=folder)


@dataclass(frozen=True)
class Scenes(SceneOffer):
    """A lamp's offer on the scenes in its own folder."""

    catalogue: str = field(kw_only=True)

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

    def check_speed_names(self) -> None:
        """Refuse a catalogue with a scene whose speeds the lamp does not name."""
        for scene in self.by_name.values():
            if scene.speed_options and self.accepts(scene):
                self.speed_labels(scene.speed_options)


@dataclass(frozen=True, slots=True)
class SceneMenu:
    codes: frozenset[int] = frozenset()
    names: tuple[tuple[int, str], ...] = ()

    def only(self, *codes: int, names: tuple[tuple[int, str], ...] = ()) -> SceneMenu:
        return replace(self, codes=frozenset(codes), names=names)


class SceneRoutes:
    @staticmethod
    def scenes_by_code(
        *,
        operations: frozenset[SceneOperation],
        scene_formats: frozenset[int] | Literal["any"],
        selects_every_scene: bool,
        before_write_interval: float,
    ) -> SceneRoute:
        """The lamp takes a scene's code and no upload."""
        return SceneRoute(
            operations=operations,
            scene_formats=scene_formats,
            uploads=False,
            selects_every_scene=selects_every_scene,
            palette_colours=None,
            confirm_start=False,
            upload_reply=None,
            before_write_interval=before_write_interval,
        )

    @staticmethod
    def scenes_by_upload(
        *,
        operations: frozenset[SceneOperation],
        scene_formats: frozenset[int] | Literal["any"],
        palette_colours: tuple[int, int] | None,
        compose: Callable[[bytes, Sequence[SpeedPage], int | None], Upload] | None,
        confirm_start: bool,
        upload_reply: LayeredReply,
        before_write_interval: float,
    ) -> SceneRoute:
        """The lamp takes uploads of the scenes it does not choose by code alone."""
        return SceneRoute(
            operations=operations,
            scene_formats=scene_formats,
            uploads=True,
            selects_every_scene=False,
            palette_colours=palette_colours,
            compose=compose,
            confirm_start=confirm_start,
            upload_reply=upload_reply,
            before_write_interval=before_write_interval,
        )


def bind_scenes(
    menu: SceneMenu,
    route: SceneRoute,
    *,
    local: tuple[int, ...] = (),
    speed_names: tuple[tuple[str, ...], ...],
    confirm: Observation,
    start: Callable[[int], bytes],
    edited_start: Callable[[int], bytes] | None,
) -> SceneOffer:
    return SceneOffer(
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
        native_recolour=route.native_recolour,
        recolouring=route.recolouring,
        palette_colours=route.palette_colours,
        compose=route.compose,
        start=start,
        edited_start=edited_start,
        confirm_start=route.confirm_start,
        upload_reply=route.upload_reply,
        before_write_interval=route.before_write_interval,
    )
