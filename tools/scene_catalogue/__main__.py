"""Write models/<sku>/scenes.json for one SKU; see docs/models.md."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from custom_components.ha_govee_led_ble.models.catalogue import MODELS_DIR

from . import build_catalogue, changed_overrides, fetch_raw, removed_identities, render

RAW_DIR = Path(__file__).parents[2] / ".build" / "scene_responses"


def run(
    sku: str,
    *,
    replay: bool,
    allow_removals: bool = False,
    allow_override_loss: bool = False,
    models_dir: Path = MODELS_DIR,
    raw_dir: Path = RAW_DIR,
) -> Path:
    if not re.fullmatch(r"[A-Z0-9]{4,8}", sku):
        raise SystemExit(f"{sku!r} is not a SKU")
    raw_path = raw_dir / f"{sku}.json"
    out = models_dir / sku.lower() / "scenes.json"
    previous = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else None
    try:
        raw = json.loads(raw_path.read_text(encoding="utf-8")) if replay else fetch_raw(sku)
        catalogue = build_catalogue(raw, sku)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"{sku}: nothing written: {error!r}") from error
    if previous is not None:
        unsafe = changed_overrides(catalogue, previous)
        if unsafe and not allow_override_loss:
            raise SystemExit(
                f"{sku}: nothing written: {len(unsafe)} hand-set entries changed upstream, first {unsafe[:5]}; "
                "review them, then pass --allow-override-loss"
            )
        if (removed := removed_identities(catalogue, previous)) and not allow_removals:
            raise SystemExit(
                f"{sku}: nothing written: the download drops {len(removed)} scenes, first {removed[:5]}; "
                "review, then pass --allow-removals"
            )
    if not replay:
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".tmp")
    partial.write_text(render(catalogue), encoding="utf-8")
    partial.replace(out)
    return out


def verify_replay() -> None:
    with TemporaryDirectory() as directory:
        for snapshot in sorted(MODELS_DIR.glob("*/scenes.json")):
            sku = snapshot.parent.name.upper()
            clean = run(sku, replay=True, models_dir=Path(directory))
            if clean.read_bytes() != snapshot.read_bytes():
                raise SystemExit(f"{sku}: clean replay differs from the refreshed catalogue")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--sku", type=str.upper, help="exactly one SKU, for example H6076")
    target.add_argument(
        "--verify-replay", action="store_true", help="compare all catalogues with a clean offline build"
    )
    parser.add_argument(
        "--replay", action="store_true", help="rebuild from the saved response in .build/ without the network"
    )
    parser.add_argument(
        "--allow-override-loss",
        action="store_true",
        help="accept a download that changes entries holding hand-set fields",
    )
    parser.add_argument(
        "--allow-removals", action="store_true", help="accept a download that drops scenes the file already has"
    )
    args = parser.parse_args()
    if args.verify_replay:
        verify_replay()
        return
    out = run(
        args.sku, replay=args.replay, allow_removals=args.allow_removals, allow_override_loss=args.allow_override_loss
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
