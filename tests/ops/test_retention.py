from cleanup import run_cleanup


def test_artifact_expiry_after_30_days(db, artifact_factory):
    artifact = artifact_factory()
    run_cleanup(db)
    assert db.scalar("select count(*) from artifacts where id=:i", {"i": artifact.id}) == 0


def test_historical_benchmark_survives_artifact_expiry(db, benchmark_result):
    run_cleanup(db)
    assert benchmark_result.reload().metrics["discovery_rate"] is not None
