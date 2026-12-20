import json

from gate_report import main


def _report(**overrides):
    report = {
        "run_id": "r1",
        "state": "COMPLETED",
        "partial": False,
        "termination_reason": None,
        "target_url": "http://demo-booking/checkout",
        "executions": [
            {"role": "EXPLORER", "state": "COMPLETED", "usage": {}},
            {"role": "FUNCTIONAL", "state": "COMPLETED", "usage": {}},
        ],
        "findings": [],
    }
    report.update(overrides)
    return report


def _write(tmp_path, report, name="report.json"):
    path = tmp_path / name
    path.write_text(json.dumps(report))
    return str(path)


def test_gate_fails_on_validated_release_eligible_finding(tmp_path, capsys):
    report = _report(
        findings=[
            {
                "id": "f1",
                "title": "Total wrong",
                "severity": "high",
                "verification_status": "CONFIRMED",
                "evidence_completeness": "COMPLETE",
                "release_eligible": True,
                "expectation_status": "VALIDATED",
            }
        ]
    )
    assert main([_write(tmp_path, report)]) == 1
    out = capsys.readouterr().out
    assert "verified=1" in out
    assert "BLOCK [high] Total wrong" in out


def test_gate_passes_complete_clean_run(tmp_path, capsys):
    report = _report(
        findings=[
            {
                "id": "f1",
                "title": "Suspected only",
                "severity": "medium",
                "verification_status": "UNVERIFIED",
                "evidence_completeness": "INCOMPLETE",
                "release_eligible": False,
                "expectation_status": "UNREVIEWED",
            }
        ]
    )
    assert main([_write(tmp_path, report)]) == 0
    assert "verified=0" in capsys.readouterr().out


def test_gate_rejects_failed_partial_run_and_empty_input(tmp_path, capsys):
    failed = _report(
        state="CANCELLED",
        partial=True,
        termination_reason="USER_CANCELLED",
        findings=[],
    )
    assert main([_write(tmp_path, failed)]) == 2
    assert "NO-TRUSTWORTHY-DECISION" in capsys.readouterr().out

    empty = tmp_path / "empty.json"
    empty.write_text("{}")
    assert main([str(empty)]) == 2
    out = capsys.readouterr().out
    assert "missing required report field" in out


def test_gate_requires_required_coverage_and_consistent_expectation(tmp_path, capsys):
    missing_role = _report(executions=[{"role": "EXPLORER", "state": "COMPLETED"}])
    assert main([_write(tmp_path, missing_role)]) == 2
    assert "required coverage missing: FUNCTIONAL" in capsys.readouterr().out

    inconsistent = _report(
        findings=[
            {
                "id": "f1",
                "title": "Unreviewed blocker",
                "verification_status": "CONFIRMED",
                "evidence_completeness": "COMPLETE",
                "release_eligible": True,
                "expectation_status": "UNREVIEWED",
            }
        ]
    )
    assert main([_write(tmp_path, inconsistent)]) == 2
    out = capsys.readouterr().out
    assert "without a validated expectation" in out


def test_gate_checks_target_and_build_identity(tmp_path, capsys):
    path = _write(tmp_path, _report())
    assert main([path, "--expect-target", "http://other.example"]) == 2
    assert "target mismatch" in capsys.readouterr().out
    assert main([path, "--expect-build", "abc123"]) == 2
    assert "build mismatch" in capsys.readouterr().out


def test_gate_rejects_invalid_input(tmp_path, capsys):
    assert main([]) == 2
    assert main([str(tmp_path / "missing.json")]) == 2
    assert "failed to load report" in capsys.readouterr().err


HASH = "a" * 64
RULE = {
    "id": "checkout-fare",
    "kind": "QUANTITY_UNIT_FARE",
    "target_url": "http://demo-booking/checkout",
    "route": "/checkout",
    "quantity_control": "Seats",
    "result_target": "#total",
    "unit_fare": "120.00",
    "precision": 2,
    "promotion_condition": "none",
    "options": ["1", "2", "3", "4"],
    "max_cases": 4,
    "source": "docs/rules/checkout.md",
    "version": "1",
}


def _attempt(status, actual, expected):
    outcome = "MET" if status == "passed" else "VIOLATED"
    return {
        "status": status,
        "measurement": {
            "kind": "NUMERIC_EQUALS",
            "target": "#total",
            "expected": expected,
            "actual": actual,
            "outcome": outcome,
        },
    }


def _comparison(case_overrides=None, **overrides):
    cases = []
    for quantity, expected in (
        ("1", "120.00"),
        ("2", "240.00"),
        ("3", "360.00"),
        ("4", "480.00"),
    ):
        cases.append(
            {
                "case_id": f"checkout-fare:q={quantity}",
                "quantity": quantity,
                "expected": expected,
                "test_sha256": HASH,
                "evidence_ids": [f"evidence-{quantity}"],
                "attempts": {
                    "candidate": [
                        _attempt("passed", expected, expected),
                        _attempt("passed", expected, expected),
                    ],
                    "reference": [
                        _attempt("passed", expected, expected),
                        _attempt("passed", expected, expected),
                    ],
                },
            }
        )
    if case_overrides:
        case_overrides(cases)
    payload = {
        "version": 1,
        "rule": RULE,
        "candidate_build": {"id": "candidate-build", "target_url": "http://demo-booking"},
        "reference_build": {"id": "reference-build", "target_url": "http://demo-booking"},
        "environment": {"browser": "chromium", "timezone": "Asia/Kolkata"},
        "required_case_ids": [
            "checkout-fare:q=1",
            "checkout-fare:q=2",
            "checkout-fare:q=3",
            "checkout-fare:q=4",
        ],
        "cases": cases,
    }
    payload.update(overrides)
    return payload


def test_gate_comparison_clean_all_four_cases_passes(tmp_path):
    report = _write(tmp_path, _report())
    comparison = _write(tmp_path, _comparison(), "comparison.json")
    assert main([report, "--comparison", comparison]) == 0


def test_gate_comparison_partial_fix_blocks_on_four_seats(tmp_path, capsys):
    def partial(cases):
        for case in cases:
            if case["case_id"].endswith("q=4"):
                case["attempts"]["candidate"] = [
                    _attempt("assertion_failed", "120.00", "480.00"),
                    _attempt("assertion_failed", "120.00", "480.00"),
                ]

    report = _write(tmp_path, _report())
    comparison = _write(tmp_path, _comparison(partial), "comparison.json")
    assert main([report, "--comparison", comparison]) == 1
    out = capsys.readouterr().out
    assert "BLOCK [case]" in out
    assert "q=4" in out


def test_gate_comparison_omitted_four_seats_is_untrustworthy(tmp_path, capsys):
    def omit_four(cases):
        cases[:] = [case for case in cases if not case["case_id"].endswith("q=4")]

    report = _write(tmp_path, _report())
    comparison = _write(tmp_path, _comparison(omit_four), "comparison.json")
    assert main([report, "--comparison", comparison]) == 2
    out = capsys.readouterr().out
    assert "required case results missing: checkout-fare:q=4" in out


def test_gate_comparison_wrong_build_missing_digest_duplicate_and_inconclusive(tmp_path, capsys):
    report = _write(tmp_path, _report())
    wrong = _comparison()
    assert main(
        [
            report,
            "--comparison",
            _write(tmp_path, wrong, "wrong.json"),
            "--expect-build",
            "other-build",
        ]
    ) == 2
    assert "candidate build mismatch" in capsys.readouterr().out

    missing_digest = _comparison(
        lambda cases: cases[0].update({"test_sha256": "not-a-digest"})
    )
    assert main([report, "--comparison", _write(tmp_path, missing_digest, "digest.json")]) == 2
    assert "missing or invalid test_sha256" in capsys.readouterr().out

    duplicate = _comparison(lambda cases: cases.append(dict(cases[0])))
    assert main([report, "--comparison", _write(tmp_path, duplicate, "dup.json")]) == 2
    assert "duplicate case" in capsys.readouterr().out

    def inconclusive(cases):
        cases[0]["attempts"]["candidate"] = [
            {"status": "execution_error"},
            {"status": "execution_error"},
        ]

    bad = _comparison(inconclusive)
    assert main([report, "--comparison", _write(tmp_path, bad, "inconclusive.json")]) == 2
    assert "not decisive" in capsys.readouterr().out


def test_gate_requires_comparison_when_requested_and_legacy_remains_readable(tmp_path, capsys):
    report = _write(tmp_path, _report())
    assert main([report, "--require-comparison"]) == 2
    assert "required versioned comparison is missing" in capsys.readouterr().out
    # Legacy complete clean report remains readable without a comparison.
    assert main([report]) == 0


def test_gate_cli_process_exit_codes(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    script = root / "scripts" / "gate_report.py"
    report = _write(tmp_path, _report())

    def partial(cases):
        for case in cases:
            if case["case_id"].endswith("q=4"):
                case["attempts"]["candidate"] = [
                    _attempt("assertion_failed", "120.00", "480.00"),
                    _attempt("assertion_failed", "120.00", "480.00"),
                ]

    def omit_four(cases):
        cases[:] = [case for case in cases if not case["case_id"].endswith("q=4")]

    clean = _write(tmp_path, _comparison(), "clean.json")
    block = _write(tmp_path := tmp_path, _comparison(partial), "partial.json")
    missing = _write(tmp_path, _comparison(omit_four), "missing.json")
    assert subprocess.run(
        [sys.executable, str(script), report, "--comparison", clean],
        capture_output=True,
        text=True,
    ).returncode == 0
    assert subprocess.run(
        [sys.executable, str(script), report, "--comparison", block],
        capture_output=True,
        text=True,
    ).returncode == 1
    assert subprocess.run(
        [sys.executable, str(script), report, "--comparison", missing],
        capture_output=True,
        text=True,
    ).returncode == 2
