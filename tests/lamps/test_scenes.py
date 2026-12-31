"""Shared catalogue rules for layered scene uploads and scene groups."""

import pytest

from custom_components.ha_govee_led_ble.models.catalogue import Scene, SceneType
from custom_components.ha_govee_led_ble.models.product import Operations, Reports
from custom_components.ha_govee_led_ble.models.scene_groups import SceneGrouping
from custom_components.ha_govee_led_ble.models.scenes import (
    ALL_LAYERED_OPERATIONS,
    ANY_FORMAT,
    FORMAT_ZERO_LAYERED_OPERATIONS,
    SceneMenu,
    SceneRoutes,
    bind_scenes,
)
from custom_components.ha_govee_led_ble.models.vocab import ACK


@pytest.mark.parametrize("versioned", [False, True])
def test_layered_groups_require_an_allowed_operation_and_a_selector_or_body(versioned: bool) -> None:
    scenes = bind_scenes(
        SceneMenu().only(1),
        SceneRoutes.scenes_by_upload(
            operations=ALL_LAYERED_OPERATIONS if versioned else FORMAT_ZERO_LAYERED_OPERATIONS,
            scene_formats=ANY_FORMAT,
            compose=None,
            palette_colours=(1, 8),
            confirm_start=False,
            upload_reply="status",
            before_write_interval=0.0,
        ),
        confirm=Reports.mode,
        speed_names=(),
        start=Operations.scene_selector,
        edited_start=None,
    )
    groups = SceneGrouping(
        2,
        1,
        2,
        lambda *_: [],
        lambda _: b"",
        lambda scene: scene.code,
        lambda _: [],
        direction_labels=("Forwards", "Reversed"),
        uploaded_types=frozenset({SceneType.LAYERED}),
        confirm=ACK,
        layout_confirm=ACK,
        layout_reread=(),
        before_write_interval=0.0,
    )
    assert groups.accepts(scenes, Scene("Local", 1, SceneType.LAYERED, b""))
    assert not groups.accepts(scenes, Scene("Missing upload", 2, SceneType.LAYERED, b""))
    assert groups.accepts(scenes, Scene("Original", 2, SceneType.LAYERED, b"\x01"))
    assert groups.accepts(scenes, Scene("Versioned", 2, SceneType.LAYERED, b"\x01", scene_format=1)) is versioned
    for kind in (SceneType.GRAFFITI, SceneType.NATIVE):
        unsupported = Scene("Local", 1, kind, b"")
        assert not scenes.accepts(unsupported)
        assert not groups.accepts(scenes, unsupported)
