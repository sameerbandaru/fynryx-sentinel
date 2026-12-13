from reports import generate_report


def test_report_generation_is_idempotent(db, run_id):
    first = generate_report(db, run_id, 1, {"findings": 0})
    second = generate_report(db, run_id, 1, {"findings": 0})
    assert first.id == second.id
    assert db.scalar("select count(*) from run_reports where run_id=:r", {"r": run_id}) == 1


def test_report_does_not_change_run_state(db, run_id):
    before = db.scalar("select state from runs where id=:i", {"i": run_id})
    generate_report(db, run_id, 1, {})
    after = db.scalar("select state from runs where id=:i", {"i": run_id})
    assert before == after
