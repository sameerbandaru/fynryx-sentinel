"""Gated live inference smoke (G6). Requires INFERENCE_API_KEY and network access.

The reservation is computed from actual configured pricing and maximum token
exposure. If the provisional $0.01 budget is insufficient the test reports the
required amount instead of bypassing the limit.
"""

import os

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("INFERENCE_API_KEY"),
    reason="live inference smoke requires INFERENCE_API_KEY",
)


def test_live_provider_smoke_reservation_and_usage(capsys):
    from fynryx_contracts import InferenceRequest
    from inference.openai_compatible import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(
        base_url=os.environ.get("INFERENCE_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.environ["INFERENCE_API_KEY"],
        models={
            "EXPLORER": os.environ.get("MODEL_EXPLORE", ""),
            "FUNCTIONAL": os.environ.get("MODEL_FUNCTIONAL", ""),
            "VERIFIER": os.environ.get("MODEL_VERIFY", ""),
        },
        pricing={
            "input": int(os.environ.get("PRICE_INPUT_UNITS", "1")),
            "output": int(os.environ.get("PRICE_OUTPUT_UNITS", "1")),
        },
    )
    request = InferenceRequest(
        model=provider.model_for("EXPLORER") or os.environ.get("MODEL_EXPLORE", ""),
        messages=[{"role": "user", "content": "Reply with a minimal JSON object {}"}],
        max_output_tokens=5,
    )
    estimate = provider.estimate_max_cost(request)
    print(f"max exposure estimate: {estimate} budget units")
    if estimate > 1:
        pytest.skip(
            f"$0.01 budget insufficient: required at least {estimate} units "
            "for maximum token exposure"
        )
    response = provider.complete(request)
    cost = provider.price_usage(response.usage)
    print(
        f"usage: input={response.usage.input_tokens} "
        f"output={response.usage.output_tokens} cost={cost} units"
    )
    captured = capsys.readouterr()
    assert "usage:" in captured.out
    assert response.usage.input_tokens >= 0
    assert response.usage.output_tokens >= 0
