import subprocess

import pytest


@pytest.mark.skipif(
    subprocess.run(["docker", "image", "inspect", "sentinel-browser:test"], capture_output=True).returncode
    != 0,
    reason="browser image not built",
)
def test_browser_container_has_no_provider_key():
    result = subprocess.run(
        ["docker", "run", "--rm", "--entrypoint", "env", "sentinel-browser:test"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert "PROVIDER_API_KEY" not in result.stdout
