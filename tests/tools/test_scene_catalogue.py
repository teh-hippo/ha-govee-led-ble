from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from custom_components.ha_govee_led_ble.models.catalogue import raw_catalogue, scenes
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import (
    Layer,
    Movement,
    QuantitySelection,
    SpeedPage,
    layered_effect_body,
    layered_scene,
)
from tools.scene_catalogue import build_catalogue, changed_overrides, render
from tools.scene_catalogue.__main__ import run

SKU = "H0001"


def test_compose_scene_preserves_upload_body() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry.update(sceneType=6, scenceParam="CgEC", speedInfo={})
    effect = build_catalogue(raw, SKU)["effects"][0]
    assert (effect["scene_type"], effect["param"]) == (6, "CgEC")


def test_compose_speed_changes_only_the_selected_movement() -> None:
    param = b"\x0a" + base64.b64decode(_layered_param())
    upload = layered_scene(param, [SpeedPage(0, move_in=(4, 97))], 1, compose=True)
    expected = param.replace(b"\x00\x00\x04\x00\x00\x06", b"\x00\x00\x61\x00\x00\x06")
    assert expected != param
    assert bytes([upload.subtype]) + upload.body == expected


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ({"speedType": 2, "speed": {"range": [1, 100], "speeds": [[50, 0], [70, 1], [70, 2]]}}, 70),
        ({"speedType": 2, "speed": {"range": [1, 100], "speeds": [[80, 1], [60, 1], [70, 2]]}}, 60),
        ({"speedType": 2, "speed": {"range": [1, 100], "speeds": [[80, 1], [0, 1], [70, 2]]}}, 70),
        ({"speeds": [{"speeds": [], "defIndex": 0}]}, None),
    ],
)
def test_matrix_catalogue_speed(config, expected) -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry.update(sceneType=5, diyEffectCode=[693], speedInfo={"supSpeed": True, "config": json.dumps(config)})
    speed = build_catalogue(raw, SKU)["effects"][0].get("speed")
    assert speed == (None if expected is None else {"minimum": 1, "maximum": 100, "default": expected})


@pytest.mark.parametrize(
    ("family", "config", "expected"),
    [
        (764, {"speed": {"defSpeed": 70, "speedRange": [30, 98]}}, {"minimum": 30, "maximum": 98, "default": 70}),
        (764, {"direction": {"defDirIndex": 1, "supportDirections": [9, 8]}}, None),
        (
            770,
            {
                "minSpeedValue": 5,
                "maxSpeedValue": 95,
                "currentSpeedValue": 20,
                "foregroud": [{"speedValue": 9, "layerFlag": 2, "layerIndex": 0}],
                "backgroud": [
                    {"speedValue": 20, "layerFlag": 1, "layerIndex": 0},
                    {"speedValue": 10, "layerFlag": 0, "layerIndex": 1},
                ],
            },
            {"minimum": 5, "maximum": 95, "default": 20, "layers": [[0, 0, 20], [2, 0, 9]]},
        ),
    ],
)
def test_drawn_and_painted_catalogue_speeds(family, config, expected) -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    param = base64.b64encode(b"\x50\x01\x00\x16").decode()
    entry.update(sceneType=5, diyEffectCode=[family], scenceParam=param, scenceName="")
    entry["speedInfo"] = {"supSpeed": True, "config": json.dumps(config)}
    assert build_catalogue(raw, SKU)["effects"][0].get("speed") == expected


def test_a_lamp_whose_page_has_no_speed_control_lists_no_speed() -> None:
    raw = _raw()
    raw["data"]["supportSpeed"] = 0
    assert not any("speed" in effect for effect in build_catalogue(raw, SKU)["effects"])


def test_a_drawn_scene_lists_the_directions_it_offers() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry.update(sceneType=5, diyEffectCode=[764], scenceParam=base64.b64encode(b"\x50\x01\x00\x16").decode())
    config = {"direction": {"defDirIndex": 1, "supportDirections": [9, 8]}}
    entry["speedInfo"] = {"supSpeed": True, "config": json.dumps(config)}
    effects = build_catalogue(raw, SKU)["effects"]
    assert effects[0]["directions"] == [9, 8]
    assert not any("directions" in effect for effect in effects[1:])


def _layered_param(count: int = 1) -> str:
    layer = Layer(
        0,
        QuantitySelection(0, continuous=False),
        0,
        ((0, 10, 0, 5, 0, 0),),
        0,
        3,
        0,
        ((255, 0, 0), (0, 0, 255)),
        (Movement(0, 0, 4), Movement(0, 0, 6)),
        0,
        b"",
    )
    return base64.b64encode(layered_effect_body([layer] * count)).decode()


def _effect(param_id: int, **fields: Any) -> dict[str, Any]:
    return {"scenceParamId": param_id, "sceneCode": 100 + param_id, "scenceParam": _layered_param(), **fields}


def _raw() -> dict[str, Any]:
    speed = {
        "supSpeed": True,
        "config": json.dumps(
            [
                {
                    "page": 0,
                    "defaultIndex": 1,
                    "moveIn": [2, 4, 6],
                    "bright": [{"brightPage": 0, "brightValue": [1, 2, 3]}],
                }
            ]
        ),
    }
    return {
        "status": 200,
        "data": {
            "supportSpeed": 1,
            "categories": [
                {
                    "categoryId": 7,
                    "categoryName": "Life",
                    "scenes": [
                        {
                            "sceneId": 1,
                            "sceneName": "Sunrise",
                            "lightEffects": [_effect(11, speedInfo=speed, cmdVersion=1)],
                        },
                        {
                            "sceneId": 2,
                            "sceneName": "Tide",
                            "lightEffects": [_effect(21, scenceName="Calm"), _effect(22)],
                        },
                        {
                            "sceneId": 3,
                            "sceneName": "Special",
                            "lightEffects": [
                                _effect(31, specialEffect=[{"supportSku": [SKU], "sceneCode": 999, "cmdVersion": 2}])
                            ],
                        },
                    ],
                }
            ],
        },
    }


@pytest.mark.parametrize("inherited", [False, True])
def test_speed_pages_beyond_the_layers_are_skipped(inherited: bool) -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry["scenceParam"] = _layered_param()
    if inherited:
        entry.update(
            scenceParam=_layered_param(2), specialEffect=[{"supportSku": [SKU], "scenceParam": _layered_param()}]
        )
    entry["speedInfo"]["config"] = json.dumps(
        [{"page": page, "defaultIndex": 0, "moveIn": [1, 2]} for page in range(2)]
    )
    assert build_catalogue(raw, SKU)["effects"][0]["speed"]["pages"] == [{"page": 0, "move_in": [1, 2]}]


def test_the_last_override_naming_the_model_sets_its_speed() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]

    def special(skus: list[str], move_in: list[int] | None) -> dict[str, Any]:
        config = json.dumps([{"page": 0, "defaultIndex": 0, "moveIn": move_in}]) if move_in else ""
        return {"supportSku": skus, "scenceParam": _layered_param(), "speedInfo": {"supSpeed": True, "config": config}}

    entry["specialEffect"] = [special([SKU], [1, 2]), special(["H0002"], [3, 4]), special([SKU], [5, 6])]
    assert build_catalogue(raw, SKU)["effects"][0]["speed"]["pages"] == [{"page": 0, "move_in": [5, 6]}]
    entry["specialEffect"].append(special([SKU], None))
    assert build_catalogue(raw, SKU)["effects"][0]["speed"]["pages"][0]["move_in"] == [2, 4, 6]
    entry["specialEffect"][-1]["speedInfo"] = {"supSpeed": False, "config": entry["speedInfo"]["config"]}
    assert "speed" not in build_catalogue(raw, SKU)["effects"][0]


def test_brightness_speeds_go_by_position() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    config = json.loads(entry["speedInfo"]["config"])
    config[0]["bright"] = [{"brightPage": 7, "brightValue": [1, 2, 3]}]
    entry["speedInfo"]["config"] = json.dumps(config)
    [page, *_] = build_catalogue(raw, SKU)["effects"][0]["speed"]["pages"]
    assert page["brightness"] == [{"block": 0, "values": [1, 2, 3]}]


def test_only_the_first_effect_offers_a_speed() -> None:
    raw = _raw()
    scene = raw["data"]["categories"][0]["scenes"][0]
    scene["lightEffects"].append(_effect(12, speedInfo=scene["lightEffects"][0]["speedInfo"]))
    first, second = build_catalogue(raw, SKU)["effects"][:2]
    assert "speed" in first and "speed" not in second


def test_exact_sku_empty_body_override_is_a_direct_scene() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry["specialEffect"] = [{"supportSku": [SKU], "scenceParamId": 12, "scenceParam": "", "sceneType": 2}]
    direct = build_catalogue(raw, SKU)["effects"][0]
    assert (direct["effect_id"], direct["code"], direct["scene_type"]) == (12, 111, 0)
    assert "param" not in direct and "speed" not in direct
    entry["specialEffect"][0]["supportSku"] = ["H0002"]
    inherited = build_catalogue(raw, SKU)["effects"][0]
    assert inherited["effect_id"] == 11 and inherited["param"] == entry["scenceParam"]


def test_builds_the_catalogue_the_loader_reads(tmp_path: Path) -> None:
    catalogue = build_catalogue(_raw(), SKU)
    effects = catalogue["effects"]

    assert [effect["name"] for effect in effects] == ["Sunrise", "Tide-Calm", "Tide-#1", "Special"]
    assert effects[0]["speed"] == {
        "default_index": 1,
        "pages": [{"page": 0, "move_in": [2, 4, 6], "brightness": [{"block": 0, "values": [1, 2, 3]}]}],
    }
    assert effects[3]["code"] == 999 and effects[3]["command_version"] == 2

    out = tmp_path / SKU.lower() / "scenes.json"
    out.parent.mkdir()
    out.write_text(render(catalogue), encoding="utf-8")
    assert json.loads(out.read_text(encoding="utf-8")) == catalogue


def test_a_shared_name_gains_its_category_then_its_ids() -> None:
    raw = _raw()
    life = raw["data"]["categories"][0]
    life["scenes"][2]["sceneName"] = "sunrise"
    raw["data"]["categories"].append(
        {
            "categoryId": 8,
            "categoryName": "Natural",
            "scenes": [{"sceneId": 4, "sceneName": "Sunrise", "lightEffects": [_effect(41)]}],
        }
    )
    assert [effect["name"] for effect in build_catalogue(raw, SKU)["effects"]] == [
        "Sunrise [Life, 1:11]",
        "Tide-Calm",
        "Tide-#1",
        "sunrise [Life, 3:31]",
        "Sunrise [Natural]",
    ]


def test_loader_accepts_the_written_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.catalogue.MODELS_DIR", tmp_path)
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / f"{SKU}.json").write_text(json.dumps(_raw()), encoding="utf-8")
    run(SKU, replay=True, models_dir=tmp_path, raw_dir=raw_dir)
    raw_catalogue.cache_clear()
    scenes.cache_clear()

    loaded = scenes(SKU.lower())
    assert loaded["sunrise"].speed_default == 1 and loaded["sunrise"].speed_options == 3
    raw_catalogue.cache_clear()
    scenes.cache_clear()


def test_type_three_body_survives_catalogue_conversion_and_loading(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    body = bytes.fromhex("01000000000000000100000000")
    raw = _raw()
    effect = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    effect.update(sceneType=3, scenceParam=base64.b64encode(body).decode(), speedInfo={"supSpeed": False})
    catalogue = build_catalogue(raw, SKU)
    out = tmp_path / SKU.lower() / "scenes.json"
    out.parent.mkdir()
    out.write_text(render(catalogue), encoding="utf-8")
    monkeypatch.setattr("custom_components.ha_govee_led_ble.models.catalogue.MODELS_DIR", tmp_path)
    raw_catalogue.cache_clear()
    scenes.cache_clear()
    try:
        assert scenes(SKU.lower())["sunrise"].param == body
        assert scenes(SKU.lower())["sunrise"].scene_type == 3
    finally:
        raw_catalogue.cache_clear()
        scenes.cache_clear()


def test_replay_uses_the_saved_response(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / f"{SKU}.json").write_text(json.dumps(_raw()), encoding="utf-8")
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: pytest.fail("network"))

    out = run(SKU, replay=True, models_dir=tmp_path, raw_dir=raw_dir)

    assert out == tmp_path / "h0001" / "scenes.json"
    assert json.loads(out.read_text(encoding="utf-8"))["sku"] == SKU


def test_fetch_saves_the_response_beside_the_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: _raw())

    run(SKU, replay=False, models_dir=tmp_path, raw_dir=tmp_path / "raw")

    assert json.loads((tmp_path / "raw" / f"{SKU}.json").read_text(encoding="utf-8")) == _raw()


def test_refuses_what_it_cannot_represent() -> None:
    refused = {"status": 400, "message": "no"}
    with pytest.raises(ValueError, match="download refused"):
        build_catalogue(refused, SKU)

    raw = _raw()
    raw["data"]["categories"][0]["scenes"][1]["lightEffects"][1]["scenceParamId"] = 21
    with pytest.raises(ValueError, match="duplicate"):
        build_catalogue(raw, SKU)


def test_speed_for_an_absent_layer_is_omitted() -> None:
    raw = _raw()
    raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]["speedInfo"]["config"] = json.dumps(
        [{"page": 5, "defaultIndex": 0, "moveIn": [1]}]
    )
    assert "speed" not in build_catalogue(raw, SKU)["effects"][0]


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (
            {"defSpeedIndex": 1, "speeds": [[{"auroraSpeeds": [1, 2, 3], "laserSpeeds": [4, 5]}]] * 2},
            {"default_index": 1, "projector_speeds": [[{"aurora": [1, 2, 3], "stars": [4, 5]}]] * 2},
        ),
        ({"defSpeedIndex": -1}, None),
    ],
)
def test_native_catalogue_speed(config, expected) -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry.update(sceneType=5, diyEffectCode=[712], speedInfo={"supSpeed": True, "config": json.dumps(config)})
    assert build_catalogue(raw, SKU)["effects"][0].get("speed") == expected


def test_single_speed_options() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    config = {"defSpeedIndex": 2, "speeds": [30, 55, 80]}
    entry.update(sceneType=5, diyEffectCode=[891], speedInfo={"supSpeed": True, "config": json.dumps(config)})
    assert build_catalogue(raw, SKU)["effects"][0]["speed"] == {"default_index": 2, "layer_speeds": [[30], [55], [80]]}
    entry.update(diyEffectCode=[892], speedInfo={"supSpeed": True, "config": '{"speeds":[{"speeds":[],"defIndex":0}]}'})
    assert "speed" not in build_catalogue(raw, SKU)["effects"][0]


def _written(tmp_path: Path, raw: dict[str, Any]) -> tuple[Path, Path]:
    models, raw_dir = tmp_path / "models", tmp_path / "raw"
    (models / SKU.lower()).mkdir(parents=True)
    out = models / SKU.lower() / "scenes.json"
    out.write_text(render(build_catalogue(raw, SKU)), encoding="utf-8")
    return out, raw_dir


def test_refresh_matches_clean_replay(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, raw_dir = _written(tmp_path, _raw())
    old = json.loads(out.read_text(encoding="utf-8"))
    out.write_text(render({**old, "refresh": False, "speed": False}), encoding="utf-8")
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: _raw())
    run(SKU, replay=False, models_dir=tmp_path / "models", raw_dir=raw_dir)
    clean = run(SKU, replay=True, models_dir=tmp_path / "clean", raw_dir=raw_dir)
    assert clean.read_bytes() == out.read_bytes()


def test_raster_catalogue_requires_a_length_checked_envelope() -> None:
    raw = _raw()
    entry = raw["data"]["categories"][0]["scenes"][0]["lightEffects"][0]
    entry.update(sceneType=5, diyEffectCode=[770], scenceParam=base64.b64encode(b"\x50\x01\x00\x16").decode())
    entry["speedInfo"]["config"] = json.dumps({"overly": [{"speedValue": 70, "layerIndex": 0}]})
    effect = build_catalogue(raw, SKU)["effects"][0]
    assert base64.b64decode(effect["param"]) == b"\x01\x00\x16"
    assert "speed" not in effect and "command_version" not in effect
    entry["scenceParam"] = base64.b64encode(b"\x50\x02\x00\x16").decode()
    with pytest.raises(ValueError, match="envelope"):
        build_catalogue(raw, SKU)


def test_refresh_refuses_removals_unless_allowed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, raw_dir = _written(tmp_path, _raw())
    before = out.read_text(encoding="utf-8")
    smaller = _raw()
    del smaller["data"]["categories"][0]["scenes"][2]
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: smaller)

    with pytest.raises(SystemExit, match="drops 1 scenes"):
        run(SKU, replay=False, models_dir=tmp_path / "models", raw_dir=raw_dir)
    assert out.read_text(encoding="utf-8") == before and not raw_dir.exists()

    run(SKU, replay=False, allow_removals=True, models_dir=tmp_path / "models", raw_dir=raw_dir)
    assert len(json.loads(out.read_text(encoding="utf-8"))["effects"]) == 3


@pytest.mark.parametrize(
    "response",
    [{"status": 500}, {"status": 200, "data": {"categories": []}}, {"status": 200, "data": {"categories": [{}]}}, []],
)
def test_invalid_response_writes_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, response: Any) -> None:
    out, raw_dir = _written(tmp_path, _raw())
    before = out.read_text(encoding="utf-8")
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: response)

    with pytest.raises(SystemExit, match="nothing written"):
        run(SKU, replay=False, models_dir=tmp_path / "models", raw_dir=raw_dir)
    assert out.read_text(encoding="utf-8") == before and not raw_dir.exists()


def test_unreachable_download_writes_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def offline(_sku: str) -> dict[str, Any]:
        raise OSError("offline")

    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", offline)
    with pytest.raises(SystemExit, match="nothing written"):
        run(SKU, replay=False, models_dir=tmp_path / "models", raw_dir=tmp_path / "raw")
    assert not (tmp_path / "models").exists()


def test_refresh_refuses_a_changed_entry_that_holds_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, raw_dir = _written(tmp_path, _raw())
    held = json.loads(out.read_text(encoding="utf-8"))
    held["effects"][1]["shared_identity"] = "native:tide"
    out.write_text(render(held), encoding="utf-8")
    before = out.read_text(encoding="utf-8")
    changed = _raw()
    changed["data"]["categories"][0]["scenes"][1]["lightEffects"][0]["sceneCode"] = 7
    monkeypatch.setattr("tools.scene_catalogue.__main__.fetch_raw", lambda _sku: changed)

    with pytest.raises(SystemExit, match=r"1 hand-set entries changed upstream, first \[\(2, 21\)\]"):
        run(SKU, replay=False, models_dir=tmp_path / "models", raw_dir=raw_dir)
    assert out.read_text(encoding="utf-8") == before and not raw_dir.exists()

    run(SKU, replay=False, allow_override_loss=True, models_dir=tmp_path / "models", raw_dir=raw_dir)
    assert "shared_identity" not in json.loads(out.read_text(encoding="utf-8"))["effects"][1]


def test_a_new_scene_sharing_a_held_name_leaves_the_held_scene_unchanged() -> None:
    grown = _raw()
    listed = grown["data"]["categories"][0]["scenes"]
    listed.append({**listed[1], "sceneId": 99})
    before, after = build_catalogue(_raw(), SKU), build_catalogue(grown, SKU)
    for catalogue in (before, after):
        catalogue["effects"][1]["shared_identity"] = "native:tide"
    assert before["effects"][1]["name"] != after["effects"][1]["name"]
    assert changed_overrides(after, before) == []
    after["effects"][1]["code"] = 7
    assert changed_overrides(after, before) == [(2, 21)]


SCRIPT = Path(__file__).parents[2] / "scripts" / "refresh-scene-catalogues.sh"
WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "scene-catalogues.yml"


def _run_script(
    tmp_path: Path, skus: list[str], failing: str = ""
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts" / SCRIPT.name)
    for sku in skus:
        (repo / "models" / sku.lower()).mkdir(parents=True)
        (repo / "models" / sku.lower() / "scenes.json").write_text("old\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "uv"
    fake.write_text(
        '#!/usr/bin/env bash\nsku="${@: -1}"\necho "$sku" >> "$CALLS"\n[[ "$sku" == "$FAILING" ]] && exit 1\n'
        'echo new > "$MODELS_DIR/${sku,,}/scenes.json"\n',
        encoding="utf-8",
    )
    fake.chmod(0o755)
    git = ("git", "-C", str(repo))
    subprocess.run([*git, "init", "-q"], check=True)  # noqa: S603
    subprocess.run([*git, "add", "-A"], check=True)  # noqa: S603
    subprocess.run([*git, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], check=True)  # noqa: S603
    output, calls = tmp_path / "output", tmp_path / "calls"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "MODELS_DIR": str(repo / "models"),
        "GITHUB_OUTPUT": str(output),
        "CALLS": str(calls),
        "FAILING": failing,
    }
    command = [str(shutil.which("bash")), str(repo / "scripts" / SCRIPT.name)]
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    return done, (output.read_text(encoding="utf-8").split() if output.exists() else [])


def test_script_asks_once_per_committed_catalogue_and_reports_change(tmp_path: Path) -> None:
    done, outputs = _run_script(tmp_path, ["H0001", "H0002"])

    assert done.returncode == 0 and outputs == ["changed=true"]
    assert sorted((tmp_path / "calls").read_text(encoding="utf-8").split()) == ["H0001", "H0002"]


def test_script_fails_every_other_sku_still_runs_and_nothing_is_proposed(tmp_path: Path) -> None:
    done, outputs = _run_script(tmp_path, ["H0001", "H0002"], failing="H0001")

    assert done.returncode == 1 and outputs == ["failed=H0001"]
    assert "H0002" in (tmp_path / "calls").read_text(encoding="utf-8")


def test_script_refuses_when_nothing_is_committed(tmp_path: Path) -> None:
    done, outputs = _run_script(tmp_path, [])

    assert done.returncode == 1 and outputs == [] and "no committed scenes.json" in done.stderr


def test_workflow_proposes_changes_only_after_a_fully_successful_refresh() -> None:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["refresh"]["steps"]
    refresh = next(step for step in steps if step.get("id") == "refresh")
    propose = next(step for step in steps if "gh pr create" in step.get("run", ""))

    assert refresh["run"] == "bash scripts/refresh-scene-catalogues.sh" and "continue-on-error" not in refresh
    assert propose["if"] == "success() && steps.refresh.outputs.changed == 'true'"
