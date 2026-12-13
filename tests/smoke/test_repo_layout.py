from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_required_directories_exist():
    for rel in [
        "apps/web", "apps/demo-booking", "services/api",
        "services/orchestrator", "services/agent",
        "packages/contracts", "benchmarks", "infrastructure", "tests", "docs",
    ]:
        assert (ROOT / rel).is_dir(), rel
