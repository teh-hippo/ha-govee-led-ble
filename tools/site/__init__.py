"""Build the GitHub Pages site from the README device table and Studio screenshots."""

from __future__ import annotations

import re
import shutil
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("index.html")
STYLES = Path(__file__).with_name("style.css")
IMAGES = ROOT / "docs" / "images"
SKU = re.compile(r"\*\*(H[0-9A-Z]{4})\*\*")


def device_groups(readme: str) -> list[tuple[str, list[str]]]:
    support = readme.split("## Device support", 1)[1].split("\n## ", 1)[0]
    groups = []
    for line in support.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 2 and (skus := SKU.findall(cells[1])):
            groups.append((cells[0], skus))
    if not groups:
        raise ValueError("README has no device-support groups")
    return groups


def render_groups(groups: list[tuple[str, list[str]]]) -> str:
    return "\n".join(
        f'<div class="group"><h3>{escape(name)}</h3><ul>'
        + "".join(f"<li>{escape(sku)}</li>" for sku in skus)
        + "</ul></div>"
        for name, skus in groups
    )


def build(output: Path) -> None:
    groups = device_groups((ROOT / "README.md").read_text(encoding="utf-8"))
    count = sum(len(skus) for _, skus in groups)
    page = (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("{{model_count}}", str(count))
        .replace("{{models}}", render_groups(groups))
    )
    shutil.rmtree(output, ignore_errors=True)
    shutil.copytree(IMAGES, output / "images")
    shutil.copy(STYLES, output / "style.css")
    (output / "index.html").write_text(page, encoding="utf-8")
    (output / ".nojekyll").touch()
