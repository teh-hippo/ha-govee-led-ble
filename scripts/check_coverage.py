"""Check Home Assistant's per-module coverage rules without rounding percentages."""

import json
import sys

MINIMUM = 95


def main() -> None:
    report = json.load(sys.stdin)
    files = report["files"]
    if not report["meta"]["branch_coverage"] or not any(path.endswith("/config_flow.py") for path in files):
        sys.exit("Expected integration branch coverage including config_flow.py")
    failures = []
    for path, result in sorted(files.items()):
        percent = result["summary"]["percent_covered"]
        full = path.endswith("/config_flow.py")
        if percent <= MINIMUM or (full and percent < 100):
            target = "100%" if full else f">{MINIMUM}%"
            failures.append(f"{path}: {percent:.3f}% (requires {target}); missing lines: {result['missing_lines']}")
    if failures:
        sys.exit("\n".join(failures))
    print(f"Integration coverage: {report['totals']['percent_covered']:.2f}%; all modules meet their thresholds.")


if __name__ == "__main__":
    main()
