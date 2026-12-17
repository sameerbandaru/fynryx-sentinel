import pytest
from agent_helpers import req
from inference.base import UnsupportedCapability


def test_capability_detection_gates_vision(fake_provider):
    assert fake_provider.capabilities().vision is False
    with pytest.raises(UnsupportedCapability):
        fake_provider.complete(req(with_image=True))


def test_retries_then_charges_budget(fake_provider, budget_spy):
    fake_provider.fail_next(2)
    fake_provider.complete(req())
    assert fake_provider.calls == 3
    assert budget_spy.reserved >= 3


def test_max_cost_is_conservative(fake_provider):
    est = fake_provider.estimate_max_cost(req(max_output_tokens=1000))
    assert est >= 1000 * fake_provider.output_price_per_token
