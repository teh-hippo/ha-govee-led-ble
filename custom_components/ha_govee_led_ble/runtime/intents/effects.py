"""Build effect uploads and playback commands."""

from ...models.catalogue import CHROMATIC_SPEED_FAMILIES, SceneType
from ...models.product import Resolved
from ...models.vocab import (
    ChromaticFamily,
    EffectKind,
    EffectRoute,
    NativeFamily,
    Start,
    native_body_kind,
)
from ...protocol.transport import Transfer, fragment_byte_indexed, fragment_word_indexed
from ...protocol.writers import (
    effect_bodies,
    native_bodies,
    projector,
    section_palette,
    source_parts,
    standard_commands,
)
from .requests import AuthoredUpload, LayeredEffect, NativeEffect, PaintDiy, PaletteDiy, SourceEffect, Uploaded


def _source_effect(m: Resolved, intent: SourceEffect) -> list[bytes]:
    route = m.effects[intent.kind]
    if route.transfer is not Transfer.BYTE_INDEX:
        raise ValueError("source effect requires a byte-indexed upload")
    if intent.kind is EffectKind.RIPPLE_COMPOSE and m.scenes is not None:
        scene = m.scenes.by_name.get(intent.target)
        if scene is None or not m.scenes.accepts(scene) or not scene.ripple:
            raise ValueError("unknown ripple scene")
        if intent.speed is not None and not scene.accepts_speed(intent.speed):
            raise ValueError("unsupported ripple speed index")
        upload = effect_bodies.layered_scene(scene.param, scene.speed_pages, intent.speed, compose=True)
        return [*upload, _start(route, intent)]
    if intent.kind not in {EffectKind.SOURCE_FADE, EffectKind.SECTION_FADE} or intent.speed is None:
        raise ValueError("invalid source fade")
    upload = source_parts.fade(
        intent.target, intent.speed, intent.palette, sections=intent.kind is EffectKind.SECTION_FADE
    )
    return [*upload, _start(route, intent)]


def _authored(m: Resolved, intent: AuthoredUpload) -> list[bytes]:
    route = m.effects[intent.kind]
    if (
        (route.encoding is None and intent.kind is not EffectKind.GROUPED)
        or route.destination_range is None
        or route.transfer not in (Transfer.BYTE_INDEX, Transfer.WORD_INDEX)
    ):
        raise ValueError("unsupported authored upload")
    fragment = fragment_word_indexed if route.transfer is Transfer.WORD_INDEX else fragment_byte_indexed
    subtype = effect_bodies.Subtype.curtain_picture if route.encoding == "curtain" else native_bodies.SUBTYPE
    if intent.kind is EffectKind.GROUPED:
        subtype = effect_bodies.Subtype.grouped_effect
    return [
        *fragment(subtype, intent.payload),
        _start(route, intent),
    ]


def _uploaded(m: Resolved, intent: PaintDiy | PaletteDiy | LayeredEffect) -> list[bytes]:
    """An uploaded effect through the lamp's route for its kind: its body, then what starts it."""
    match intent:
        case PaintDiy(effect, speed, level, background, groups):
            route = m.effects[EffectKind.PAINTED]
            if route.transfer is Transfer.WORD_INDEX:
                points = tuple(native_bodies.PaintGroup(fill, indices) for fill, indices in groups)
                layer = native_bodies.PaintLayer(points, effect, speed, level, 1, 10_000)
                paint = native_bodies.encode(native_bodies.PaintBody((layer,), background, 100, 0))
                return [*fragment_word_indexed(native_bodies.SUBTYPE, paint), _start(route, intent)]
            route = _transferred(m, EffectKind.PAINTED, Transfer.BYTE_INDEX)
            return [*effect_bodies.paint_diy(effect, speed, level, background, groups), _start(route, intent)]
        case PaletteDiy(pairs, speed, palette, combined, _code, layout, tail):
            route = m.effects[EffectKind.PALETTE_COMBINED if combined else EffectKind.PALETTE]
            if m.palette is None:
                raise ValueError("model has no palette authoring specification")
            if m.palette.section_families:
                return [*section_palette.upload(intent.sections, paired=combined), _start(route, intent)]
            minimum, maximum = m.palette.colour_bounds(pairs)
            if not minimum <= len(palette) <= maximum:
                raise ValueError(f"palette must contain {minimum} to {maximum} colours")
            bulbs = {item.code: item for item in m.palette.families if item.layout == "bulb"}
            if layout == "bulb" or any(code in bulbs for code, _ in pairs):
                family = bulbs.get(pairs[0][0])
                if combined or len(pairs) != 1 or family is None or layout != family.layout:
                    raise ValueError("bulb palette requires its own single-effect selector")
                if isinstance(family, ChromaticFamily) != isinstance(intent.bulb, effect_bodies.ChromaticSettings):
                    raise ValueError("bulb palette settings do not match this controller")
                return [*effect_bodies.bulb_palette(*pairs[0], speed, palette, intent.bulb), _start(route, intent)]
            if route.upload_destination:
                body = effect_bodies.early_palette_diy(
                    pairs,
                    speed,
                    palette,
                    combined=combined,
                    layout=layout,
                    tail=tail,
                    slot=_start_code(route, intent),
                )
            else:
                body = _PALETTE_UPLOADS[route.transfer](
                    pairs, speed, palette, combined=combined, layout=layout, tail=tail
                )
            return [*body, _start(route, intent)]
    route = _transferred(m, EffectKind.LAYERED, Transfer.BYTE_INDEX)
    geometry = None
    if not intent.scene and m.geometry.fit_layered and m.lights is not None:
        geometry = effect_bodies.SceneGeometry(m.lights)
    return [*effect_bodies.layered_effect(intent.layers, geometry), _start(route, intent)]


_PALETTE_UPLOADS = {Transfer.BYTE_INDEX: effect_bodies.palette_diy, Transfer.EARLY: effect_bodies.early_palette_diy}


def _transferred(m: Resolved, kind: EffectKind, transfer: Transfer) -> EffectRoute:
    """The lamp's route for a kind whose only writer uses this transfer."""
    route = m.effects[kind]
    if route.transfer is not transfer:
        raise ValueError(f"{kind.replace('_', ' ')} effects have no {route.transfer} writer")
    return route


def _start(route: EffectRoute, intent: Uploaded) -> bytes:
    code = _start_code(route, intent)
    return (
        standard_commands.diy_selector(code)
        if _start_mode(route, intent) is Start.DIY
        else standard_commands.scene_selector(code)
    )


def _start_mode(route: EffectRoute, intent: Uploaded) -> Start:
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


def _scene(m: Resolved, key: str, speed_option: int | None = None, body: bytes | None = None) -> list[bytes]:
    assert m.scenes is not None
    scene = m.scenes.by_name.get(key)
    if scene is None:
        raise ValueError(f"{m.sku} has no scene {key!r}")
    if not m.scenes.accepts(scene):
        raise ValueError(f"{m.sku} scene {key!r} needs a scene format this lamp lacks")
    upload: list[bytes] = []
    param = b"" if m.scenes.by_selector(scene) else (body or scene.param)
    if speed_option is not None and not scene.accepts_speed(speed_option):
        raise ValueError(f"{m.sku} scene {key!r} has no speed option {speed_option}")
    speed = scene.speed_default if speed_option is None else speed_option
    if param and scene.scene_type in {SceneType.LAYERED, SceneType.COMPOSE}:
        layer_speed = None if body is not None and speed_option is None else speed
        upload = effect_bodies.layered_scene(
            param, scene.speed_pages, layer_speed, compose=scene.scene_type is SceneType.COMPOSE
        )
    elif param and scene.scene_type is SceneType.NATIVE:
        family = m.native_families.get(scene.native_family) if scene.native_family is not None else None
        if family is not None:
            param = family.from_catalogue(param)
        if scene.speed_range is not None and speed_option is not None:
            param = native_bodies.matrix_speed(param, speed_option)
        elif scene.native_speeds and speed is not None:
            speeds = scene.native_speeds[speed]
            if scene.native_family in CHROMATIC_SPEED_FAMILIES:
                (value,) = speeds
                param = native_bodies.chromatic_speed(param, value)
            else:
                param = native_bodies.layer_speeds(param, speeds)
        elif scene.projector_speeds and speed is not None:
            param = projector.speeds(param, scene.projector_speeds[speed])
        if m.scenes.native_upload is not None:
            upload = m.scenes.native_upload(param)
        else:
            if family is None or family.body is EffectKind.SIZED_PALETTE:
                raise ValueError("native scene has no family route on this identity")
            if family.body is EffectKind.GROUPED:
                positions = m.effects[EffectKind.GROUPED].positions
                assert positions is not None
                param = effect_bodies.grouped_scene(positions, param)
            upload = _native_upload(family, param)
    elif param and scene.scene_type is SceneType.PALETTE:
        upload = effect_bodies.palette_scene(param)
    elif param and scene.scene_type is SceneType.GRAFFITI:
        upload = effect_bodies.graffiti_scene(param)
    elif param:
        raise ValueError(f"scene type {scene.scene_type} has no writer")
    return [*upload, standard_commands.scene_selector(scene.code)]


def _native(m: Resolved, intent: NativeEffect) -> list[bytes]:
    family = m.native_families.get(intent.family)
    if family is None:
        raise ValueError(f"{m.sku} with this identity has no native family {intent.family}")
    if native_body_kind(intent.body) is not family.body:
        raise ValueError("native body does not match its family")
    if isinstance(intent.body, native_bodies.SizedPaletteBody):
        body = intent.body
        if intent.scene or intent.speeds:
            raise ValueError("sized palette families take only authored content")
        if not any(
            variant.variant == body.variant and len(body.palette) >= variant.palette_min for variant in family.variants
        ):
            raise ValueError("sized palette body is outside the family's variant bounds")
    if intent.scene:
        route = EffectRoute(family.transfer, Start.SCENE)
    elif intent.spatial:
        if not family.spatial_variants:
            raise ValueError("native family does not support spatial authoring")
        route = m.effects[EffectKind.SPATIAL]
    elif (authored := m.effects.get(family.body)) is not None:
        route = authored
    else:
        raise ValueError(f"{m.sku} with this identity takes no authored content of family {intent.family}")
    encoded = native_bodies.encode(intent.body)
    if intent.speeds:
        encoded = native_bodies.layer_speeds(encoded, intent.speeds)
    return [*_native_upload(family, encoded), _start(route, intent)]


def _native_upload(family: NativeFamily, body: bytes) -> list[bytes]:
    if family.transfer is Transfer.BYTE_INDEX:
        return fragment_byte_indexed(family.subtype, body)
    if family.transfer is Transfer.WORD_INDEX:
        return fragment_word_indexed(family.subtype, body)
    raise ValueError("native body has no writer for this transfer")
