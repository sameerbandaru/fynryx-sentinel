from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_images_are_pinned():
    config = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    for name, service in config["services"].items():
        image = service.get("image")
        if not image:
            continue
        assert ":latest" not in image, name
        assert ":" in image and image.rsplit(":", 1)[1], f"{name} image has no tag: {image}"
        tag = image.rsplit(":", 1)[1]
        assert tag not in {"2", "7", "16", "22"}, f"{name} uses a floating major tag: {image}"


def test_dockerfiles_do_not_use_latest_and_use_frozen_lockfile():
    for dockerfile in (ROOT / "infrastructure" / "docker").glob("*.Dockerfile"):
        text = dockerfile.read_text()
        assert ":latest" not in text, dockerfile.name
        if "pnpm" in text:
            assert "--frozen-lockfile" in text, dockerfile.name
            assert "pnpm-lock.yaml" in text, dockerfile.name
