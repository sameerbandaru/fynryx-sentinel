import pytest

from verifier.matrix import classify


@pytest.mark.parametrize(
    "a1,a2,expected",
    [
        ("REPRODUCED", "REPRODUCED", "CONFIRMED"),
        ("REPRODUCED", "NOT_REPRODUCED", "INTERMITTENT"),
        ("NOT_REPRODUCED", "NOT_REPRODUCED", "UNVERIFIED"),
        ("EXECUTION_FAILED", "REPRODUCED", "INCONCLUSIVE"),
    ],
)
def test_outcomes_do_not_depend_on_model_assistance(a1, a2, expected):
    # classify takes no provider/model input; repeated calls are identical.
    assert classify(a1, a2).value == expected
    assert classify(a1, a2).value == expected
