"""Shared catalogue rules for layered scene uploads and scene groups."""

import pytest

from custom_components.ha_govee_led_ble.models.catalogue import Scene, SceneType
from custom_components.ha_govee_led_ble.models.product import Operations, Reports
from custom_components.ha_govee_led_ble.models.scenes import (
    ALL_LAYERED_OPERATIONS,
    ANY_FORMAT,
    FORMAT_ZERO_LAYERED_OPERATIONS,
    SceneMenu,
    SceneRoutes,
    bind_scenes,
)


@pytest.mark.parametrize("versioned", [False, True])
def test_layered_groups_require_an_allowed_operation_and_a_selector_or_body(versioned: bool) -> None:
    scenes = bind_scenes(
        SceneMenu("test").only(1),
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
    assert scenes.accepts_group(Scene("Local", 1, SceneType.LAYERED, b""))
    assert not scenes.accepts_group(Scene("Missing upload", 2, SceneType.LAYERED, b""))
    assert scenes.accepts_group(Scene("Original", 2, SceneType.LAYERED, b"\x01"))
    assert scenes.accepts_group(Scene("Versioned", 2, SceneType.LAYERED, b"\x01", scene_format=1)) is versioned
    for kind in (SceneType.GRAFFITI, SceneType.NATIVE):
        unsupported = Scene("Local", 1, kind, b"")
        assert not scenes.accepts(unsupported)
        assert not scenes.accepts_group(unsupported)
