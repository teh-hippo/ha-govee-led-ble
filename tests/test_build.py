from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tomllib
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.package import verify_archive

_REPO = Path(__file__).parents[1]
_BUILD_FILES = (
    "Makefile",
    ".node-version",
    ".kaitai-version",
    "scripts/generate-frontend.sh",
    "scripts/generate-kaitai.sh",
    "scripts/check_kaitai_generated_protocol.py",
    "scripts/package.py",
)
_CONTRACT_FILES = (
    "const.py",
    "effect_catalogue.py",
    "effect_catalogue_families.py",
    "effect_catalogue_models.py",
    "effect_catalogue_registry.py",
    "effect_catalogue_templates.py",
    "effect_contracts.py",
    "effect_deployments.py",
    "effect_domain.py",
    "effect_identity.py",
    "effect_migration.py",
    "effect_preview.py",
    "effect_scene_defaults.py",
    "effect_scenes.py",
    "effect_storage.py",
    "effect_template_defaults.py",
    "effect_websocket_payloads.py",
    "scenes.py",
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_project_and_manifest_versions_match() -> None:
    project = tomllib.loads((_REPO / "pyproject.toml").read_text(encoding="utf-8"))
    manifest = json.loads((_REPO / "custom_components/ha_govee_led_ble/manifest.json").read_text(encoding="utf-8"))

    assert manifest["version"] == project["project"]["version"]


def _executable(path: Path, content: str) -> None:
    _write(path, content)
    path.chmod(0o755)


@pytest.fixture
def build_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "repo"
    for relative in _BUILD_FILES:
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_REPO / relative, destination)

    _write(root / "scripts/kaitai-runtime-roots.txt", "sample\n")
    _write(root / "scripts/kaitai-runtime-outputs.txt", "__init__.py\nsample.py\n")
    _write(root / "tools/ble/kaitai/sample.ksy", "meta:\n  id: sample\n")
    _write(root / "tools/ble/kaitai/shared.ksy", "meta:\n  id: shared\n")
    _write(
        root / "tools/ble/kaitai/speculative/candidate.ksy",
        "meta:\n  id: candidate\ndoc: SPECULATIVE fixture\n",
    )

    integration = root / "custom_components/ha_govee_led_ble"
    _write(integration / "__init__.py", 'DOMAIN = "ha_govee_led_ble"\n')
    _write(integration / "manifest.json", '{"domain":"ha_govee_led_ble","version":"1.0.0"}\n')
    _write(integration / "py.typed", "")
    _write(integration / "scene_catalogues/H617A.json", '{"scenes":[]}\n')
    _write(integration / "frontend/editor-loader.js", "export const loader = true;\n")
    _write(integration / "frontend/editor.js", "export const fallback = true;\n")
    _write(integration / "__pycache__/ignored.pyc", "cache")
    _write(integration / ".cache/ignored", "cache")
    for filename in _CONTRACT_FILES:
        _write(integration / filename, "\n")

    _write(root / "frontend/src/panel.ts", 'export const panel = "fixture";\n')
    _write(root / "frontend/src/contracts.ts", "export const API_VERSION = 1;\n")
    _write(root / "frontend/package.json", '{"name":"fixture","private":true}\n')
    _write(root / "frontend/package-lock.json", '{"name":"fixture","lockfileVersion":3}\n')
    _write(root / "frontend/tsconfig.json", "{}\n")
    _write(root / "frontend/vite.config.ts", "export default {};\n")
    _write(root / "frontend/vite.dev.config.ts", "export default {};\n")
    _write(root / "frontend/vitest.config.ts", "export default {};\n")
    _write(root / "frontend/tests/fixtures/backend-contracts.json", "{}\n")
    _write(root / "tools/generate_frontend_contract_fixtures.py", "\n")

    bin_dir = root / "test-bin"
    node_version = (root / ".node-version").read_text(encoding="utf-8").strip()
    _executable(
        bin_dir / "node",
        f"""#!/usr/bin/env bash
set -euo pipefail
printf 'v{node_version}\\n'
""",
    )
    _executable(
        bin_dir / "kaitai-struct-compiler",
        """#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

if "--version" in sys.argv:
    print("kaitai-struct-compiler 0.11")
    raise SystemExit

if log_path := os.environ.get("FAKE_KAITAI_LOG"):
    with Path(log_path).open("a") as log:
        log.write(" ".join(sys.argv[1:]) + "\\n")
output = Path(sys.argv[sys.argv.index("--outdir") + 1])
output.mkdir(parents=True, exist_ok=True)
inputs = [Path(value) for value in sys.argv if value.endswith(".ksy")]
for path in inputs:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source = f'BUILD = "{digest}"\\n'
    if path.stem == "sample" and (order := os.environ.get("FAKE_IMPORT_ORDER")):
        prefix = (
            f"from {sys.argv[sys.argv.index('--python-package') + 1]} import "
            if "--python-package" in sys.argv else "import "
        )
        source = "import sys\\n" + "".join(prefix + name + "\\n" for name in order.split(",")) + source
    (output / f"{path.stem}.py").write_text(source, encoding="utf-8")
""",
    )
    _executable(
        bin_dir / "npm",
        """#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

root = Path.cwd()
args = sys.argv[1:]
if log_path := os.environ.get("FAKE_GATE_LOG"):
    with Path(log_path).open("a") as log:
        log.write("npm " + " ".join(args) + "\\n")
if "--version" in sys.argv:
    print("11.17.0")
    raise SystemExit
if "ci" in sys.argv:
    destination = root / "frontend/node_modules/.package-lock.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / "frontend/package-lock.json", destination)
    raise SystemExit
if "build" not in sys.argv:
    if any(command in args for command in ("typecheck", "test:unit", "test:browser")):
        assert (root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py").is_file()
        assert (root / "frontend/tests/fixtures/backend-contracts.json").is_file()
        raise SystemExit(1 if os.environ.get("FAKE_GATE_FAILURE") in args else 0)
    raise SystemExit(f"unsupported npm invocation: {sys.argv[1:]}")
output = Path(os.environ["FRONTEND_OUT_DIR"])
output.mkdir(parents=True, exist_ok=True)
source = b"".join(path.read_bytes() for path in sorted((root / "frontend/src").glob("*.ts")))
digest = hashlib.sha256(source).hexdigest()[:8]
(output / "effect-studio-bootstrap.js").write_text(f'export const build = "{digest}";\\n', encoding="utf-8")
(output / "manifest.json").write_text(
    json.dumps(
        {"bootstrap": "effect-studio-bootstrap.js", "chunks": []},
        indent=2,
    ) + "\\n",
    encoding="utf-8",
)
""",
    )
    _executable(
        bin_dir / "diff",
        """#!/usr/bin/env bash
set -euo pipefail
if [[ -n "${FAKE_ORDER_LOG:-}" ]]; then
    printf 'diff\\n' >>"$FAKE_ORDER_LOG"
fi
exec /usr/bin/diff "$@"
""",
    )
    _executable(
        bin_dir / "uv",
        """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if log_path := os.environ.get("FAKE_GATE_LOG"):
    with Path(log_path).open("a") as log:
        log.write("uv " + " ".join(args) + "\\n")
if any(arg.endswith("check_kaitai_generated_protocol.py") for arg in args):
    generated = Path(os.environ["KAITAI_GENERATED_DIR"])
    assert generated.is_dir()
    if log_path := os.environ.get("FAKE_ORDER_LOG"):
        with Path(log_path).open("a") as log:
            log.write(f"parser:{generated}\\n")
if "tools.generate_frontend_contract_fixtures" in args:
    assert Path("custom_components/ha_govee_led_ble/generated_protocol/sample.py").is_file()
    path = Path("frontend/tests/fixtures/backend-contracts.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\\n")
if os.environ.get("FAKE_GATE_FAILURE") == "ruff" and "ruff" in args:
    raise SystemExit(1)
""",
    )
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    return root, env


def _make(root: Path, env: dict[str, str], *targets: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(  # noqa: S603
        ["/usr/bin/make", "--no-print-directory", *targets],
        cwd=root,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    return result


def _generated_files(root: Path) -> list[Path]:
    integration = root / "custom_components/ha_govee_led_ble"
    frontend = integration / "frontend"
    return [
        integration / "generated_protocol/__init__.py",
        integration / "generated_protocol/sample.py",
        frontend / "effect-studio-bootstrap.js",
        frontend / "manifest.json",
    ]


def _make_fails(root: Path, env: dict[str, str], *targets: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(  # noqa: S603
        ["/usr/bin/make", "--no-print-directory", *targets],
        cwd=root,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, f"{result.stdout}\n{result.stderr}"
    return result


@pytest.mark.parametrize(
    ("target", "failure"), [("check-fast", ""), ("check", "ruff"), ("check", "typecheck"), ("check", "")]
)
def test_gate_prepares_once_and_fails_before_expensive_checks(
    build_repo: tuple[Path, dict[str, str]], target: str, failure: str
) -> None:
    root, env = build_repo
    fixture = root / "frontend/tests/fixtures/backend-contracts.json"
    fixture.unlink()
    log = root / "gate.log"
    env.update(FAKE_GATE_LOG=str(log), FAKE_GATE_FAILURE=failure)

    (_make_fails if failure else _make)(root, env, target)

    commands = log.read_text().splitlines()
    assert commands.count("uv sync --locked") == 1
    if failure == "ruff":
        assert not fixture.exists()
        assert not any(path.exists() for path in _generated_files(root))
    else:
        assert fixture.is_file()
        assert all(path.is_file() for path in _generated_files(root))
        assert commands.count("uv run --no-sync python -m tools.generate_frontend_contract_fixtures") == 1
    if failure or target == "check-fast":
        assert not (root / ".build/verify-protocol").exists()
        assert not any("pytest" in command or "test:browser" in command for command in commands)
    else:
        assert commands.count("npm --prefix frontend run test:unit") == 1
        verification = next(command for command in commands if "pytest tests/test_kaitai_protocol.py" in command)
        full_tests = next(command for command in commands if "pytest tests/ -n" in command)
        assert (
            commands.index("npm --prefix frontend run typecheck")
            < commands.index(verification)
            < commands.index(full_tests)
        )
        assert commands.index(full_tests) < commands.index("npm --prefix frontend run test:browser")


def test_build_is_incremental_and_rebuilds_missing_outputs(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _make(root, env, "build")
    generated = _generated_files(root)
    mtimes = {path.relative_to(root): path.stat().st_mtime_ns for path in generated}

    _make(root, env, "build")
    assert {path.relative_to(root): path.stat().st_mtime_ns for path in generated} == mtimes

    protocol = root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py"
    protocol_content = protocol.read_bytes()
    protocol.unlink()
    _make(root, env, "protocol")
    assert protocol.read_bytes() == protocol_content

    frontend = root / "custom_components/ha_govee_led_ble/frontend"
    bootstrap = frontend / "effect-studio-bootstrap.js"
    bootstrap_content = bootstrap.read_bytes()
    bootstrap.unlink()
    _make(root, env, "frontend")
    assert bootstrap.read_bytes() == bootstrap_content

    protocol_source = root / "tools/ble/kaitai/sample.ksy"
    protocol_source.write_text("meta:\n  id: sample\nseq: []\n", encoding="utf-8")
    _make(root, env, "protocol")
    assert protocol.read_bytes() != protocol_content

    manifest = frontend / "manifest.json"
    manifest_mtime = manifest.stat().st_mtime_ns
    frontend_source = root / "frontend/src/panel.ts"
    frontend_source.write_text('export const panel = "source-stale";\n', encoding="utf-8")
    _make(root, env, "frontend")
    assert bootstrap.read_bytes() != bootstrap_content
    assert manifest.stat().st_mtime_ns > manifest_mtime

    for filename in _CONTRACT_FILES:
        if not filename.startswith("effect_catalogue"):
            continue
        manifest_mtime = manifest.stat().st_mtime_ns
        contract = root / "custom_components/ha_govee_led_ble" / filename
        contract.write_text("# Changed catalogue contract\n", encoding="utf-8")
        _make(root, env, "frontend")
        assert manifest.stat().st_mtime_ns > manifest_mtime, filename


def test_frontend_build_prunes_legacy_chunks(
    build_repo: tuple[Path, dict[str, str]],
) -> None:
    root, env = build_repo
    frontend = root / "custom_components/ha_govee_led_ble/frontend"
    legacy_chunk = "effect-studio-shell-legacy.js"
    (frontend / legacy_chunk).write_text("export const legacy = true;\n", encoding="utf-8")
    (frontend / "manifest.json").write_text(
        json.dumps(
            {
                "bootstrap": "effect-studio-bootstrap.js",
                "chunks": [legacy_chunk],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    _make(root, env, "frontend")

    assert not (frontend / legacy_chunk).exists()
    assert json.loads((frontend / "manifest.json").read_text(encoding="utf-8"))["chunks"] == []


def test_verify_kaitai_rejects_the_wrong_compiler_version(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    compiler = root / "test-bin/kaitai-struct-compiler"

    _make(root, env, "verify-kaitai")
    compiler.write_text("#!/usr/bin/env bash\nprintf 'kaitai-struct-compiler 0.10\\n'\n", encoding="utf-8")

    result = _make_fails(root, env, "verify-kaitai")
    assert "0.11 is required" in result.stderr
    assert "found: kaitai-struct-compiler 0.10" in result.stderr


def test_protocol_build_tracks_and_generates_nested_roots(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _write(root / "scripts/kaitai-runtime-roots.txt", "speculative/candidate\n")
    _write(root / "scripts/kaitai-runtime-outputs.txt", "__init__.py\ncandidate.py\n")

    _make(root, env, "protocol")

    generated = root / "custom_components/ha_govee_led_ble/generated_protocol"
    candidate = generated / "candidate.py"
    assert candidate.is_file()
    assert not (generated / "sample.py").exists()

    first_mtime = candidate.stat().st_mtime_ns
    source = root / "tools/ble/kaitai/speculative/candidate.ksy"
    source.write_text("meta:\n  id: candidate\ndoc: SPECULATIVE changed fixture\n", encoding="utf-8")
    _make(root, env, "protocol")
    assert candidate.stat().st_mtime_ns > first_mtime

    _make(root, env, "verify-protocol")


def test_protocol_generation_canonicalises_peer_imports(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _write(root / "scripts/kaitai-runtime-roots.txt", "sample\nshared\nspeculative/candidate\n")
    _write(root / "scripts/kaitai-runtime-outputs.txt", "__init__.py\nsample.py\nshared.py\ncandidate.py\n")
    env["FAKE_IMPORT_ORDER"] = "shared,candidate"

    _make(root, env, "protocol", "verify-protocol")

    runtime = root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py"
    assert runtime.read_text(encoding="utf-8").splitlines()[:3] == [
        "import sys",
        "from custom_components.ha_govee_led_ble.generated_protocol import candidate",
        "from custom_components.ha_govee_led_ble.generated_protocol import shared",
    ]
    assert (root / ".build/verify-protocol/all/sample.py").read_text(encoding="utf-8").splitlines()[:3] == [
        "import sys",
        "import candidate",
        "import shared",
    ]

    env["FAKE_IMPORT_ORDER"] = "candidate,shared"
    _make(root, env, "verify-protocol")


def test_protocol_verification_compiles_once_and_derives_runtime(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _write(root / "scripts/kaitai-runtime-roots.txt", "sample\nshared\nspeculative/candidate\n")
    _write(root / "scripts/kaitai-runtime-outputs.txt", "__init__.py\nsample.py\nshared.py\ncandidate.py\n")
    env["FAKE_IMPORT_ORDER"] = "shared,candidate"
    _make(root, env, "protocol")
    runtime = root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py"
    expected = runtime.read_bytes()
    log = root / "kaitai.log"
    env["FAKE_KAITAI_LOG"] = str(log)

    _make(root, env, "verify-protocol")

    invocations = log.read_text(encoding="utf-8").splitlines()
    assert len(invocations) == 1
    assert "--python-package" not in invocations[0]
    assert (root / ".build/verify-protocol/runtime/sample.py").read_bytes() == expected
    assert runtime.read_bytes() == expected


def test_protocol_freshness_rejects_stale_and_missing_mirror_before_independent_parsers(
    build_repo: tuple[Path, dict[str, str]],
) -> None:
    root, env = build_repo
    _make(root, env, "protocol")
    runtime = root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py"
    order = root / "order.log"
    env["FAKE_ORDER_LOG"] = str(order)

    runtime.write_text("stale\n", encoding="utf-8")
    stale = runtime.read_bytes()
    result = _make_fails(root, env, "verify-protocol-fresh")
    assert "stale or incompatible" in result.stderr
    assert runtime.read_bytes() == stale
    assert order.read_text(encoding="utf-8").splitlines() == ["diff"]

    shutil.rmtree(runtime.parent)
    result = _make_fails(root, env, "verify-protocol-fresh")
    assert "mirror is missing" in result.stderr
    assert not any(event.startswith("parser:") for event in order.read_text(encoding="utf-8").splitlines())

    _make(root, env, "protocol")
    fresh = runtime.read_bytes()
    _make(root, env, "verify-protocol-fresh")
    assert runtime.read_bytes() == fresh
    events = order.read_text(encoding="utf-8").splitlines()
    assert events[-2] == "diff"
    assert events[-1] == "parser:.build/verify-protocol-fresh/all"

    extra = runtime.with_name("extra.py")
    extra.write_text("incompatible\n", encoding="utf-8")
    result = _make_fails(root, env, "verify-protocol-fresh")
    assert "stale or incompatible" in result.stderr
    assert order.read_text(encoding="utf-8").splitlines()[-1] == "diff"


def test_verification_rejects_modified_and_extra_outputs(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _make(root, env, "build")
    protocol = root / "custom_components/ha_govee_led_ble/generated_protocol/sample.py"
    frontend = root / "custom_components/ha_govee_led_ble/frontend"
    bootstrap = frontend / "effect-studio-bootstrap.js"

    protocol_content = protocol.read_bytes()
    protocol.write_text("modified\n", encoding="utf-8")
    _make_fails(root, env, "verify-protocol")
    _make_fails(root, env, "package")
    assert protocol.read_text(encoding="utf-8") == "modified\n"
    assert not (root / "dist/ha_govee_led_ble.zip").exists()
    protocol.write_bytes(protocol_content)

    extra_protocol = protocol.with_name("extra.py")
    extra_protocol.write_text("extra\n", encoding="utf-8")
    _make_fails(root, env, "verify-protocol")
    extra_protocol.unlink()

    bootstrap_content = bootstrap.read_bytes()
    bootstrap.write_text("modified\n", encoding="utf-8")
    _make_fails(root, env, "verify-frontend")
    assert bootstrap.read_text(encoding="utf-8") == "modified\n"
    assert not (root / "dist/ha_govee_led_ble.zip").exists()
    bootstrap.write_bytes(bootstrap_content)

    extra_frontend = frontend / "effect-studio-extra.js"
    extra_frontend.write_text("extra\n", encoding="utf-8")
    _make_fails(root, env, "verify-frontend")
    extra_frontend.unlink()


def test_package_has_stable_runtime_layout_and_metadata(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _make(root, env, "package")
    archive_path = root / "dist/ha_govee_led_ble.zip"
    checksum_path = root / "dist/ha_govee_led_ble.zip.sha256"
    first_archive = archive_path.read_bytes()
    first_checksum = checksum_path.read_text(encoding="ascii")

    _make(root, env, "package")
    assert archive_path.read_bytes() == first_archive
    assert checksum_path.read_text(encoding="ascii") == first_checksum
    assert first_checksum == f"{sha256(first_archive).hexdigest()}  ha_govee_led_ble.zip\n"

    with ZipFile(archive_path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        assert names == sorted(names)
        assert "__init__.py" in names
        assert "manifest.json" in names
        assert "py.typed" in names
        assert "generated_protocol/sample.py" in names
        assert "scene_catalogues/H617A.json" in names
        assert "frontend/editor-loader.js" in names
        assert "frontend/editor.js" in names
        assert "frontend/effect-studio-bootstrap.js" in names
        assert not any(name.startswith(("custom_components/", "scripts/", "tools/", "frontend/src/")) for name in names)
        assert not any("__pycache__" in name or name.endswith(".pyc") or name.startswith(".") for name in names)
        for info in infos:
            mode = info.external_attr >> 16
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.create_system == 3
            assert stat.S_IFMT(mode) == stat.S_IFREG
            assert stat.S_IMODE(mode) == 0o644
            assert info.extra == b""
            assert info.comment == b""
    verify_archive(root / "custom_components/ha_govee_led_ble", archive_path)


def test_package_verification_rejects_source_drift(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _make(root, env, "package")
    source = root / "custom_components/ha_govee_led_ble"
    archive = root / "dist/ha_govee_led_ble.zip"

    (source / "manifest.json").write_text('{"domain":"changed"}\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="content differs"):
        verify_archive(source, archive)


def test_clean_rebuilds_generated_outputs(build_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = build_repo
    _make(root, env, "package")
    generated = _generated_files(root)
    baseline = {path.relative_to(root): path.read_bytes() for path in generated}

    _make(root, env, "clean")

    assert not (root / ".build").exists()
    assert not (root / "dist").exists()
    assert not any(path.exists() for path in generated)

    _make(root, env, "build", "verify-generated")
    assert {path.relative_to(root): path.read_bytes() for path in generated} == baseline
