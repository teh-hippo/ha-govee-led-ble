"""Saved documents survive transport, but playback still checks the destination."""

import pytest

from custom_components.ha_govee_led_ble.effects import grouped
from custom_components.ha_govee_led_ble.effects.compiler import compile_content, content_route
from custom_components.ha_govee_led_ble.effects.content import MAX_EFFECT_DOCUMENT_BYTES, Item
from custom_components.ha_govee_led_ble.effects.templates import layered_template, music_template, video_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from tests.effects.fixtures import METEORS
from tests.identified import resolve_for
from tests.lamps import HRGBIC as STRIP
from tests.lamps import HTRANSFER, HVIDEO, choices

HRGBIC = resolve_for(STRIP)


def test_unknown_editor_round_trips_without_granting_playback() -> None:
    document = Item.new("Imported", {"kind": "future", "layers": [1]}).to_dict()
    document.update(target_hint={"lights": 30}, extensions={"revision": 3}, content_hash="stored")
    restored = Item.from_dict(document)
    assert restored.to_dict() == document
    assert content_route(HRGBIC, restored.content) is None
    with pytest.raises(EffectError, match="cannot be applied"):
        compile_content(HRGBIC, restored.content)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("version", True, "positive integer"),
        ("schema_version", 99, "unsupported"),
        ("content_hash", None, "content hash"),
        ("name", "  ", "effect name"),
        ("updated_at", "", "timestamp"),
        ("updated_at", "yesterday", "ISO"),
        ("updated_at", "2026-01-01T00:00", "time zone"),
        ("origin", {"kind": "unknown"}, "origin"),
        ("content", [], "mapping"),
        ("content", {"kind": []}, "kind"),
        ("extensions", {"scale": float("nan")}, "JSON"),
        ("extensions", {"data": "x" * MAX_EFFECT_DOCUMENT_BYTES}, "must not exceed"),
    ],
)
def test_import_rejects_invalid_documents(field: str, value: object, reason: str) -> None:
    document = Item.new("Saved", {"kind": "music"}).to_dict()
    with pytest.raises(EffectError, match=reason):
        Item.from_dict({**document, field: value})


def test_removed_templates_cannot_be_recreated_from_another_lamp() -> None:
    with pytest.raises(KeyError, match="music template"):
        music_template(resolve_for(HTRANSFER), "rhythm")
    with pytest.raises(KeyError, match="music template"):
        music_template(HRGBIC, "withdrawn")
    with pytest.raises(KeyError, match="video template"):
        video_template(resolve_for(HVIDEO, protocol="2/1"), "withdrawn")
    with pytest.raises(KeyError, match="video template"):
        video_template(HRGBIC, "movie")
    with pytest.raises(KeyError, match="layered preset"):
        layered_template(HRGBIC, -1)


def test_grouped_editor_requires_every_colour_group() -> None:
    model = METEORS
    draft = layered_template(model, model.layered_presets[0].preset_id)
    draft["grouped"]["palettes"].pop()
    with pytest.raises(EffectError, match="number of template colour groups"):
        grouped.materialise(draft, model)


def test_drawing_refuses_an_unknown_mode_before_encoding() -> None:
    editor = choices.own_editor("drawing")
    draft = editor.studio()["drawing"]["content"]
    with pytest.raises(EffectError, match="drawing kind or mode"):
        editor.encode({**draft, "mode": "unknown"})
