"""Benchmark isolation: defect manifest and reset controls stay server-side."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "apps" / "demo-booking"


def test_defect_manifest_is_never_served_from_public():
    assert (DEMO / "lib" / "defects.json").is_file()
    public_manifests = list((DEMO / "public").glob("**/*defect*"))
    assert public_manifests == []


def test_reset_route_requires_verifier_token_and_is_routable():
    routes = list((DEMO / "app").glob("**/reset/route.ts"))
    assert len(routes) == 1
    route = routes[0]
    source = route.read_text(encoding="utf-8")
    assert "x-verifier-token" in source
    assert "VERIFIER_TOKEN" in source
    assert "status: 403" in source
    # Next treats app/__test__ as a private (unrouted) folder; the routable
    # path uses %5F escapes so /__test__/reset is reachable only through the
    # explicit route handler.
    assert "app/__test__" not in route.as_posix()
    assert "%5F" in route.as_posix()


def test_no_scoring_or_adjudication_logic_in_demo_app():
    for path in DEMO.rglob("*.ts*"):
        if "node_modules" in path.parts or path.name == "defects.json":
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        assert "release_eligible" not in source
        assert "reproduction_success" not in source
