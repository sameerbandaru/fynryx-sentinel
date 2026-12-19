from compare_builds import classify_attempt, classify_comparison


def test_classifies_broken_vs_fixed_comparison():
    assert classify_attempt({"status": "assertion_failed"}, {"status": "passed"}) == "REGRESSION"
    assert classify_attempt({"status": "passed"}, {"status": "assertion_failed"}) == "FIX_VERIFIED"
    assert classify_attempt({"status": "assertion_failed"}, {"status": "assertion_failed"}) == "BOTH_FAIL"
    assert classify_attempt({"status": "passed"}, {"status": "passed"}) == "BOTH_PASS"
    assert classify_attempt({"status": "execution_error"}, {"status": "passed"}) == "INCONCLUSIVE"
    assert classify_attempt({"status": "error"}, {"status": "passed"}) == "INCONCLUSIVE"


def test_comparison_requires_consistent_attempts():
    assert (
        classify_comparison(
            [{"status": "passed"}, {"status": "passed"}],
            [{"status": "assertion_failed"}, {"status": "assertion_failed"}],
        )
        == "FIX_VERIFIED"
    )
    assert (
        classify_comparison(
            [{"status": "passed"}, {"status": "assertion_failed"}],
            [{"status": "assertion_failed"}, {"status": "assertion_failed"}],
        )
        == "INCONCLUSIVE"
    )
    assert classify_comparison([], [{"status": "passed"}]) == "INCONCLUSIVE"
