import subprocess

import pytest

IMAGE = "sentinel-browser:test"

pytestmark = pytest.mark.skipif(
    subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True
    ).returncode
    != 0,
    reason="browser image not built; build it with infrastructure/docker/browser.Dockerfile",
)


def _run(args, entrypoint=None, network=None):
    command = ["docker", "run", "--rm"]
    if entrypoint:
        command += ["--entrypoint", entrypoint]
    if network:
        command += ["--network", network]
    command.append(IMAGE)
    command += args
    return subprocess.run(command, capture_output=True, text=True, timeout=120)


@pytest.fixture
def run_container():
    def run(service, cmd):
        assert service == "browser"
        if cmd == ["env"]:
            return _run([], entrypoint="env")
        if cmd == ["id", "-u"]:
            return _run(["-u"], entrypoint="id")
        if cmd[0] == "sh":
            return _run(cmd[1:], entrypoint="sh", network="none")
        raise AssertionError(f"unsupported command {cmd}")

    return run


def test_browser_container_has_no_provider_env(run_container):
    env = run_container("browser", ["env"]).stdout
    assert "OPENAI_API_KEY" not in env
    assert "ANTHROPIC_API_KEY" not in env
    assert "PROVIDER_API_KEY" not in env


def test_browser_cannot_reach_internal_api(run_container):
    result = run_container(
        "browser",
        ["sh", "-c", "wget -T 2 -qO- http://api:8000/health || echo BLOCKED"],
    )
    assert "BLOCKED" in result.stdout


def test_browser_runs_non_root(run_container):
    assert run_container("browser", ["id", "-u"]).stdout.strip() != "0"
