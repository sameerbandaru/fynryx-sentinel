from cleanup import run_cleanup


def test_benchmark_result_is_immutable_after_artifact_expiry(db, benchmark_result):
    before = benchmark_result.reload().metrics
    run_cleanup(db)
    after = benchmark_result.reload().metrics
    assert after == before
    assert after["discovery_rate"] is not None
