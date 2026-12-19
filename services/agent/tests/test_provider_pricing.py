from fynryx_contracts import InferenceRequest, InferenceUsage
from inference.openai_compatible import OpenAICompatibleProvider


def _provider(pricing):
    return OpenAICompatibleProvider(
        base_url="https://example.invalid/v1",
        api_key="test-key",
        models={"EXPLORER": "model"},
        pricing=pricing,
    )


def test_estimate_covers_prompt_upper_bound_and_output_at_per_1k_pricing():
    provider = _provider({"input": 10, "output": 20})
    request = InferenceRequest(
        model="model",
        messages=[{"role": "user", "content": "x" * 4000}],
        max_output_tokens=1000,
    )
    # 4000+ serialized chars -> at least 4000 input tokens * 10 / 1000 = 40 units,
    # plus 1000 output tokens * 20 / 1000 = 20 units.
    assert provider.estimate_max_cost(request) >= 60


def test_price_usage_scales_per_1k_tokens_and_rounds_up():
    provider = _provider({"input": 2, "output": 4})
    usage = InferenceUsage(input_tokens=500, output_tokens=500)
    assert provider.price_usage(usage) == 3
    small = InferenceUsage(input_tokens=41, output_tokens=18)
    assert provider.price_usage(small) == 1


def test_zero_pricing_costs_zero():
    provider = _provider({"input": 0, "output": 0})
    request = InferenceRequest(model="model", messages=[{"role": "user", "content": "hi"}])
    assert provider.estimate_max_cost(request) == 0
    assert provider.price_usage(InferenceUsage(input_tokens=100, output_tokens=100)) == 0
