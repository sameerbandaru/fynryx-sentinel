from fynryx_contracts import (
    InferenceResponse,
    InferenceUsage,
    ProviderCapabilities,
)

from inference.base import ProviderError, UnsupportedCapability


class FakeProvider:
    output_price_per_token = 1

    def __init__(self, vision: bool = False):
        self.calls = 0
        self._fail = 0
        self._vision = vision
        self.budget_spy = None

    def fail_next(self, n: int) -> None:
        self._fail = n

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            tool_calling=True,
            structured_output=True,
            vision=self._vision,
            max_context=128000,
        )

    def complete(self, request):
        if request.images and not self._vision:
            raise UnsupportedCapability("vision is not supported by this provider")
        last_error = None
        for _ in range(3):
            self.calls += 1
            if self.budget_spy is not None:
                self.budget_spy.reserve()
            if self._fail > 0:
                self._fail -= 1
                last_error = ProviderError("transient provider failure")
                continue
            return InferenceResponse(
                content="{}",
                usage=InferenceUsage(input_tokens=10, output_tokens=10),
            )
        raise last_error or ProviderError("provider failed")

    def estimate_max_cost(self, request) -> int:
        return (request.max_output_tokens or 1000) * self.output_price_per_token

    def price_usage(self, usage) -> int:
        return usage.input_tokens + usage.output_tokens

    def model_for(self, role: str) -> str:
        return f"fake-{role}"
