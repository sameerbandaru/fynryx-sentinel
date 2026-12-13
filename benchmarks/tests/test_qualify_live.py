from types import SimpleNamespace

import pytest

from qualify_live import qualify_live


@pytest.fixture
def fake_live_batch():
    runs = [
        SimpleNamespace(
            id=f"run-{index}",
            discovery_rate=0.6 + index * 0.01,
            false_positive_prop=0.1,
            reproduction_success=0.9,
        )
        for index in range(6)
    ]
    return SimpleNamespace(batch_id="batch-1", runs=runs)


def test_live_batch_is_predetermined_and_complete(fake_live_batch):
    result = qualify_live(fake_live_batch)
    assert result.batch_id == fake_live_batch.batch_id
    assert len(result.runs) == 6
    assert result.preserved_attempts == 6


def test_live_batch_reports_median_and_variability(fake_live_batch):
    result = qualify_live(fake_live_batch)
    assert "discovery_rate" in result.medians
    assert result.variability["discovery_rate"] >= 0
