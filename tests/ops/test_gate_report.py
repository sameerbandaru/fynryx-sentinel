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


def _write(tmp_path, report):
    path = tmp_path / "report.json"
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
