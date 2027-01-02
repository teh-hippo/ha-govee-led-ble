"""Build effect uploads and playback commands."""

from collections.abc import Callable, Sequence
from typing import Any

from ...models.catalogue import Scene, SceneType
from ...models.lamp_presets import StoredScene
from ...models.product import Resolved
from ...models.vocab import (
    EffectKind,
    EffectName,
    EffectRoute,
    NativeFamily,
    Start,
)
from ...protocol.transport import FRAGMENTS, Transfer, Upload, fragment_byte_indexed
from ...protocol.writers import (
    effect_bodies,
)
from ...protocol.writers.effect_bodies import SpeedPage
from ...protocol.writers.recolour import Recolour
from .requests import AuthoredUpload, Intent, LayeredEffect, NativeEffect, PaintDiy, PaletteDiy, Uploaded
from .requests import Scene as SavedScene


def _authored(m: Resolved, intent: AuthoredUpload) -> list[bytes]:
    route = m.effects[intent.kind]
    if (
        route.editor is None
        or (route.destination_range is None and route.fixed_code is None)
        or route.transfer not in FRAGMENTS
    ):
        raise ValueError("unsupported authored upload")
    return [
        *FRAGMENTS[route.transfer](route.editor.subtype, intent.payload),
        _start(m, route, intent),
    ]


def _uploaded(m: Resolved, intent: PaintDiy | PaletteDiy | LayeredEffect) -> list[bytes]:
    """An uploaded effect through the lamp's route for its kind: its body, then what starts it."""
    match intent:
        case PaintDiy(effect, speed, level, background, background_level, groups):
            route = m.effects[EffectKind.PAINTED]
            if m.paint is not None and m.paint.body is not None:
                painted = m.paint.body(effect, speed, level, background, background_level, groups)
                assert m.paint.own_subtype is not None  # stated with the body
                return [
                    *FRAGMENTS[route.transfer](m.paint.own_subtype, painted),
                    _start(m, route, intent),
                ]
            route = _transferred(m, EffectKind.PAINTED, Transfer.BYTE_INDEX)
            wrap = m.paint is not None and m.paint.counts_wrap
            return [
                *effect_bodies.paint_diy(effect, speed, level, background, groups, wrap=wrap),
                _start(m, route, intent),
            ]
        case PaletteDiy(pairs, speed, palette, combined):
            route = m.effects[EffectKind.PALETTE_COMBINED if combined else EffectKind.PALETTE]
            if m.palette is None or m.palette.own_body(pairs) is not (intent.own_body is not None):
                raise ValueError("palette settings do not match this controller")
            if intent.own_body is not None:
                assert m.palette.own_subtype is not None  # the palette is refused without it
                return [*fragment_byte_indexed(m.palette.own_subtype, intent.own_body), _start(m, route, intent)]
            minimum, maximum = m.palette.colour_bounds(pairs)
            if not minimum <= len(palette) <= maximum:
                raise ValueError(f"palette must contain {minimum} to {maximum} colours")
            if route.upload_destination or route.transfer is Transfer.COUNTED:
                slot = _start_code(route, intent) if route.upload_destination else route.body_destination
                assert slot is not None  # a counted route states it
                body = effect_bodies.counted_upload_palette_diy(pairs, speed, palette, combined=combined, slot=slot)
            else:
                body = effect_bodies.palette_diy(pairs, speed, palette, combined=combined)
            return [*body, _start(m, route, intent)]
    route = _transferred(m, EffectKind.LAYERED, Transfer.BYTE_INDEX)
    return [*effect_bodies.layered_effect(intent.layers), _start(m, route, intent)]


def _transferred(m: Resolved, kind: EffectName, transfer: Transfer) -> EffectRoute:
    """The lamp's route for a kind whose only writer uses this transfer."""
    route = m.effects[kind]
    if route.transfer is not transfer:
        raise ValueError(f"{kind.replace('_', ' ')} effects have no {route.transfer} writer")
    return route


def _start(m: Resolved, route: EffectRoute, intent: Uploaded) -> bytes:
    code = _start_code(route, intent)
    if isinstance(intent, LayeredEffect) and intent.scene:
        assert m.scenes is not None and m.scenes.edited_start is not None
        return m.scenes.edited_start(code)
    return route.write_start(code)


def _start_mode(route: EffectRoute, intent: Uploaded) -> Start:
    """The colour mode the lamp reports once it is started."""
    return Start.SCENE if isinstance(intent, LayeredEffect) and intent.scene else route.start


def _start_code(route: EffectRoute, intent: Uploaded) -> int:
    """Catalogue scene selectors do not apply to authored uploads."""
    if isinstance(intent, LayeredEffect) and intent.scene:
        return intent.code
    if route.fixed_code is not None:
        return route.fixed_code
    if route.destination_range is not None:
        return route.destination(intent.code)
    return intent.code


def _scene(
    m: Resolved, key: str, speed_option: int | None = None, body: bytes | None = None, colour: int | None = None
) -> list[bytes]:
    scene, upload = scene_upload(m, key, speed_option, body, colour)
    assert m.scenes is not None
    return [*(upload.frames if upload else ()), m.scenes.start(scene.code)]


def _colour_turn(m: Resolved, colour: int | None) -> int:
    """The hue turn a scene request runs at."""
    offered = None if m.scenes is None else m.scenes.recolouring
    if colour is None:
        return 0 if offered is None else offered.start
    if offered is None or colour not in offered.offsets:
        raise ValueError(f"{m.sku} has no scene colour shift of {colour}")
    return colour


def _scene_recolour(m: Resolved, scene: Scene, turn: int, chosen: int | None) -> Recolour | None:
    recolour = m.scene_recolour(scene) if turn else None
    if chosen and recolour is None:
        raise ValueError(f"{m.sku} scene {scene.label!r} offers no colour shift")
    return recolour


def _shifted_native(family: NativeFamily | None, recolour: Recolour, param: bytes, turn: int) -> bytes:
    """The shift reads a body as the catalogue has it."""
    if family is None:
        return recolour.shifted(param, turn)
    return family.from_catalogue(recolour.shifted(family.to_catalogue(param), turn))


def _native_scene(
    m: Resolved, scene: Scene, param: bytes, speed: int | None, recolour: Recolour | None, turn: int
) -> Upload:
    """A native scene's body: its speed, then any colour shift, then as the lamp's editor writes it."""
    assert m.scenes is not None
    family = m.native_families.get(scene.native_family) if scene.native_family is not None else None
    if family is not None:
        param = family.from_catalogue(param)
    option: Any = None
    if scene.speed_range:
        option = speed
    if option is not None and scene.layer_speeds:
        option = (option, scene.speed_default, scene.layer_speeds)
    if scene.native_speeds and speed is not None:
        option = scene.native_speeds[speed]
    if option is not None:
        set_speeds = m.scenes.native_speeds or (family.set_speeds if family else None)
        if set_speeds is None:
            raise ValueError("this scene's speeds have no writer on this identity")
        param = set_speeds(param, option)
    if recolour is not None:
        param = _shifted_native(family, recolour, param, turn)
    if m.scenes.native_upload is not None:
        return m.scenes.native_upload(param)
    if family is None:
        raise ValueError("native scene has no family route on this identity")
    return _native_upload(family, family.rewrite_scene(param) if family.rewrite_scene else param)


def scene_upload(
    m: Resolved,
    key: str,
    speed_option: int | None = None,
    body: bytes | None = None,
    colour: int | None = None,
    compose: Callable[[bytes, Sequence[SpeedPage], int | None], Upload] | None = None,
) -> tuple[Scene, Upload | None]:
    """The lamp's scene and what it uploads before its selector."""
    assert m.scenes is not None
    scene = m.scenes.by_name.get(key)
    if scene is None:
        raise ValueError(f"{m.sku} has no scene {key!r}")
    if not m.scenes.accepts(scene):
        raise ValueError(f"{m.sku} scene {key!r} needs a scene format this lamp lacks")
    upload: Upload | None = None
    param = b"" if m.scenes.by_selector(scene) else (body or scene.param)
    if speed_option is not None and not scene.accepts_speed(speed_option):
        raise ValueError(f"{m.sku} scene {key!r} has no speed option {speed_option}")
    speed = scene.speed_default if speed_option is None else speed_option
    if compose and m.device_presets and m.device_presets.speed and not scene.speed_options and scene.speed_pages:
        # A button uses its starting step even when only the ripple has speeds.
        speed = m.device_presets.speed.unmoved
    turn = _colour_turn(m, colour)
    recolour = _scene_recolour(m, scene, turn, colour)
    # Speed and colour are separate bytes, so the shift can go on before the writers that apply the speed.
    if param and recolour is not None and scene.scene_type is not SceneType.NATIVE:
        param = recolour.shifted(param, turn)
    if param and scene.scene_type in {SceneType.LAYERED, SceneType.COMPOSE}:
        layer_speed = None if body is not None and speed_option is None else speed
        composed = scene.scene_type is SceneType.COMPOSE
        if composed and (writer := compose or m.scenes.compose):
            upload = writer(param, scene.speed_pages, layer_speed)
        else:
            upload = effect_bodies.layered_scene(param, scene.speed_pages, layer_speed, compose=composed)
    elif param and scene.scene_type is SceneType.NATIVE:
        upload = _native_scene(m, scene, param, speed, recolour, turn)
    elif param and scene.scene_type is SceneType.PALETTE:
        upload = effect_bodies.palette_scene(param)
    elif param and scene.scene_type is SceneType.GRAFFITI:
        upload = effect_bodies.graffiti_scene(param)
    elif param:
        raise ValueError(f"scene type {scene.scene_type} has no writer")
    return scene, upload


def saved_upload(m: Resolved, key: str, saved: Intent | None) -> tuple[Scene, Upload | None]:
    """A scene's upload as the user keeps it on this lamp: its saved speed, body and colour shift."""
    if not isinstance(saved, SavedScene):
        return scene_upload(m, key)
    return scene_upload(m, key, saved.speed, saved.body, saved.colour)


def preset_scene(m: Resolved, key: str, saved: Intent | None = None) -> StoredScene:
    """A scene as the lamp's own button keeps it: the user's saved version, else the catalogue's."""
    kept = saved if isinstance(saved, SavedScene) else None
    own = m.device_presets.speed if m.device_presets else None
    if own is None or (kept and kept.body):
        scene, upload = saved_upload(m, key, saved)
    else:
        assert m.scenes is not None
        known = m.scenes.by_name.get(key)
        speed = kept.speed if kept else None
        if speed is None and known and known.speed_pages and known.speed_options:
            speed = own.unmoved
        scene, upload = scene_upload(m, key, speed, colour=kept.colour if kept else None, compose=own.compose)
    return StoredScene(scene.code, upload)


def _native(m: Resolved, intent: NativeEffect) -> list[bytes]:
    family = m.native_families.get(intent.family)
    if family is None:
        raise ValueError(f"{m.sku} with this identity has no native family {intent.family}")
    if intent.body.kind != family.body:
        raise ValueError("native body does not match its family")
    if intent.scene:
        route = None
    elif intent.spatial:
        route = m.effects[EffectKind.SPATIAL]
    else:
        route = m.effects[family.body]
    encoded = intent.body.upload()
    if intent.speeds:
        if family.set_speeds is None:
            raise ValueError("this family's speeds have no writer")
        encoded = family.set_speeds(encoded, intent.speeds)
    if intent.scene and (turn := _colour_turn(m, intent.colour)):
        if family.recolour is None:
            raise ValueError("this family offers no colour shift")
        encoded = family.from_catalogue(family.recolour.shifted(family.to_catalogue(encoded), turn))
    elif intent.colour:
        raise ValueError("only a catalogue scene takes a colour shift")
    if route is None:
        assert m.scenes is not None
        start = m.scenes.start(intent.code)
    else:
        start = _start(m, route, intent)
    return [*_native_upload(family, encoded).frames, start]


def _native_upload(family: NativeFamily, body: bytes) -> Upload:
    if family.transfer is Transfer.COUNTED:
        raise ValueError("native body has no writer for this transfer")
    return Upload(family.subtype, body, family.transfer)
