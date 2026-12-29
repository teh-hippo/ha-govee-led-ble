"""Compare resolved operation inventories with independently recorded evidence."""

import argparse
import csv
import sys
from collections.abc import Iterator
from dataclasses import fields
from hashlib import sha256
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import Resolved, SectionReport
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import EffectKind
from custom_components.ha_govee_led_ble.protocol.converters import BrightnessRegister

type Key = tuple[str, str, str]


def operations(model: Resolved) -> Iterator[str]:
    yield "identity"
    yield "connection"
    for capability in model.capabilities:
        yield f"light:{capability}"
    if brightness := model.light.brightness:
        held = brightness.scale
        scale = f"{held.low}-{held.high}" if isinstance(held, BrightnessRegister) else "percent"
        yield f"brightness:{scale}"
    for part in model.parts:
        for member in fields(part.controls):
            if getattr(part.controls, member.name) is not None:
                yield f"part:{part.key}:{member.name}"
    for control in model.controls:
        yield f"control:{control}"
    for action in model.actions:
        yield f"action:{action.name}"
    for setting in model.video_settings:
        yield f"video:{setting}"
    for design in model.designs:
        for kind in design.kinds:
            key = f"design:{design.editor.name}:{kind}"
            yield key
            if kind not in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED) or not model.palette:
                continue
            for family in model.palette.families:
                if kind == EffectKind.PALETTE_COMBINED and not family.supports_multi:
                    continue
                for style in family.substyles:
                    yield f"{key}:{family.code}/{style.code}"
    for report in model.reports:
        yield f"report:{report.name}"
        if isinstance(report, SectionReport):
            source = "combined" if Read.SEGMENTS in model.status.bulk else "standalone"
            layout = "colour" if report.colour_only else "level_colour"
            yield f"report:{report.name}:{source}:{layout}:{report.size}"
    for read in model.reads:
        yield f"read:{read}"
    for name in ("dreamview", "device_presets", "layout"):
        if getattr(model, name) is not None:
            yield name


def inventory(skus: list[str]) -> dict[Key, str]:
    rows = {}
    for sku in skus:
        product = MODELS[sku]
        for index, model in enumerate(product.variants, 1):
            unit = model.unit
            versions = (unit.firmware, unit.hardware, unit.wifi_firmware, unit.wifi_hardware)
            sample = " ".join(
                [
                    "name-chosen" if unit.name_chosen else unit.protocol,
                    *(version.text or "-" for version in versions),
                ]
            )
            for operation in operations(model):
                rows[sku, str(index), operation] = sample
    return rows


def fingerprints(skus: list[str]) -> dict[str, str]:
    """Stamp each model with its own files and everything shared, but not other models' files."""
    others = {sku.lower() for sku in MODELS}
    shared = sha256()
    own = {sku: sha256() for sku in skus}
    for root in (Path("custom_components"), Path("frontend/src")):
        for path in sorted(root.rglob("*"), key=str):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            line = f"{sha256(path.read_bytes()).hexdigest()}  {path}\n".encode()
            model = path.stem if path.parent.name == "generated" else path.parent.name
            if model not in others:
                shared.update(line)
            elif model.upper() in own:
                own[model.upper()].update(line)
    return {sku: sha256(shared.digest() + digest.digest()).hexdigest() for sku, digest in own.items()}


def summarise(actual: dict[Key, str]) -> Iterator[tuple[str, str, str]]:
    """Yield one row per operation with the variants that offer it."""
    variants: dict[tuple[str, str], list[str]] = {}
    for sku, variant, operation in actual:
        variants.setdefault((sku, operation), []).append(variant)
    for (sku, operation), offered in sorted(variants.items()):
        every = len(offered) == len(MODELS[sku].variants)
        yield sku, operation, "all" if every else ",".join(sorted(offered, key=int))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skus", nargs="*", type=str.upper)
    parser.add_argument("--summary", action="store_true", help="One row per operation, without evidence")
    parser.add_argument("--compare", type=Path, help="Private evidence TSV (see docs/evidence.md)")
    args = parser.parse_args()
    skus = args.skus or sorted(MODELS)
    if unknown := set(skus) - MODELS.keys():
        parser.error(f"Unknown models: {sorted(unknown)}")
    if not all(Path(folder).is_dir() for folder in ("custom_components", "frontend/src")):
        parser.error("Run from the repository root")
    actual = inventory(skus)
    output = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    if args.summary:
        if args.compare:
            parser.error("Use --summary or --compare, not both")
        output.writerow(("sku", "operation", "variants"))
        output.writerows(summarise(actual))
        return
    revisions = fingerprints(skus)
    claims: dict[Key, tuple[str, str]] = {}
    if args.compare:
        with args.compare.open(encoding="utf-8", newline="") as source:
            for number, row in enumerate(csv.reader(source, delimiter="\t"), 1):
                if len(row) != 6 or not all(value.strip() for value in row):
                    parser.error(f"Expected six non-empty fields at row {number}")
                stamp, sku, variant, operation, verdict, evidence = row
                key = sku, variant, operation
                if sku not in skus or stamp != revisions[sku] or key in claims:
                    parser.error(f"Stale, out-of-scope or duplicate claim at row {number}")
                if verdict not in {"reused", "distinct", "unsupported", "unresolved"}:
                    parser.error(f"Invalid verdict at row {number}")
                claims[key] = verdict, evidence
    output.writerow(("revision", "sku", "variant", "operation", "status", "evidence", "sample", "registered_ids"))
    gaps = False
    for key in sorted(actual.keys() | claims.keys()):
        status, evidence = claims.get(key, ("unresolved", ""))
        if key not in actual:
            status = "missing"
        gaps |= status not in {"reused", "distinct"}
        output.writerow(
            (revisions[key[0]], *key, status, evidence, actual.get(key, ""), ",".join(MODELS[key[0]].protocols))
        )
    if args.compare and gaps:
        sys.exit(1)


if __name__ == "__main__":
    main()
