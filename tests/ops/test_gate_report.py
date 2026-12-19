import json

from gate_report import main


def test_gate_fails_on_release_eligible_finding(tmp_path, capsys):
    report = {
        "run_id": "r1",
        "state": "COMPLETED",
        "findings": [
            {
                "id": "f1",
                "title": "Total wrong",
                "severity": "high",
                "release_eligible": True,
            }
        ],
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    assert main([str(path)]) == 1
    out = capsys.readouterr().out
    assert "verified=1" in out
    assert "BLOCK [high] Total wrong" in out


def test_gate_passes_without_release_eligible_findings(tmp_path, capsys):
    report = {
        "run_id": "r1",
        "state": "COMPLETED",
        "findings": [
            {
                "id": "f1",
                "title": "Suspected only",
                "severity": "medium",
                "release_eligible": False,
            }
        ],
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    assert main([str(path)]) == 0
    assert "verified=0" in capsys.readouterr().out


def test_gate_rejects_invalid_input(tmp_path, capsys):
    assert main([]) == 2
    assert main([str(tmp_path / "missing.json")]) == 2
    assert "failed to load report" in capsys.readouterr().err
