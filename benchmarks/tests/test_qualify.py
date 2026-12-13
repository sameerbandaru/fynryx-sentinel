from types import SimpleNamespace

import pytest

from qualify import qualify


def make_run(**overrides):
    values = dict(
        id="r1",
        findings=[],
        candidates=1,
        environment="defective",
        execution_succeeded=True,
        coverage=0.8,
        completed_journeys=3,
        product_failure=False,
        complete=True,
        external_failure=False,
        failed_run_id=None,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def finding(outcome="PTP"):
    return SimpleNamespace(adjudication=outcome)


@pytest.fixture
def batch_with_pending():
    return SimpleNamespace(runs=[make_run(findings=[finding("PA")])])


@pytest.fixture
def batch_with_crash():
    return SimpleNamespace(runs=[make_run(product_failure=True)])


@pytest.fixture
def batch_with_provider_outage():
    return SimpleNamespace(
        runs=[make_run(external_failure=True, failed_run_id="r1", complete=False)]
    )


@pytest.fixture
def batch_zero_defective():
    return SimpleNamespace(runs=[make_run(candidates=0)])


@pytest.fixture
def batch_zero_clean_low_coverage():
    return SimpleNamespace(
        runs=[make_run(candidates=0, environment="clean", coverage=0.3)]
    )


@pytest.fixture
def batch_fully_adjudicated():
    return SimpleNamespace(runs=[make_run(findings=[finding("PTP")])])


def test_pending_adjudication_blocks_qualification(batch_with_pending):
    assert qualify(batch_with_pending).passed is False
    assert "PENDING_ADJUDICATION" in qualify(batch_with_pending).reasons


def test_product_failure_is_not_replaced(batch_with_crash):
    result = qualify(batch_with_crash)
    assert result.passed is False
    assert result.replaced_runs == []


def test_external_infrastructure_failure_may_be_replaced(batch_with_provider_outage):
    result = qualify(batch_with_provider_outage)
    assert result.replaced_runs == ["r1"]


def test_zero_candidates_defective_is_failure(batch_zero_defective):
    assert qualify(batch_zero_defective).passed is False


def test_zero_candidates_clean_requires_coverage(batch_zero_clean_low_coverage):
    assert qualify(batch_zero_clean_low_coverage).passed is False


def test_result_is_provisional_while_adjudication_pending(batch_with_pending):
    assert qualify(batch_with_pending).frozen is False


def test_result_is_frozen_once_adjudication_complete(batch_fully_adjudicated):
    assert qualify(batch_fully_adjudicated).frozen is True
