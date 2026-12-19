from pathlib import Path

from tools.site import IMAGES, ROOT, build, device_groups


def test_site_lists_every_readme_model_and_image(tmp_path: Path) -> None:
    skus = [sku for _, group in device_groups((ROOT / "README.md").read_text(encoding="utf-8")) for sku in group]
    build(tmp_path)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "{{" not in page
    assert f"{len(skus)} supported models" in page
    assert all(f"<li>{sku}</li>" in page for sku in skus)
    assert all((tmp_path / "images" / image.name).exists() for image in IMAGES.glob("*.png"))
    assert (tmp_path / "style.css").exists()
