from agent_helpers import candidate
from runtime.findings import emit_candidate


def test_equivalent_findings_merge_by_fingerprint(db, lease):
    emit_candidate(db, lease, candidate("/checkout", "total", "120.00", "0.00"))
    emit_candidate(db, lease, candidate("/checkout", "total", "120.00", "0.00"))
    assert db.scalar("select count(*) from findings") == 1
