from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REQUIRED = [
    "tests/security/test_ssrf_boundary.py",
    "tests/security/test_browser_boundary.py",
    "tests/security/test_prompt_injection.py",
    "tests/security/test_destructive_actions.py",
    "tests/security/test_evidence_leakage.py",
    "tests/reliability/test_duplicate_delivery.py",
    "tests/reliability/test_stale_writes.py",
    "tests/reliability/test_cancellation.py",
    "tests/reliability/test_budget_exhaustion.py",
    "tests/reliability/test_report_idempotency.py",
    "tests/reliability/test_verification_determinism.py",
]


def test_all_mandatory_suites_exist():
    for rel in REQUIRED:
        assert (ROOT / rel).is_file(), rel
