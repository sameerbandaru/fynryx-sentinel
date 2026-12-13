from typing import Protocol

from fynryx_contracts import (
    InferenceRequest,
    InferenceResponse,
    InferenceUsage,
    ProviderCapabilities,
)


class UnsupportedCapability(RuntimeError):
    pass


class ProviderError(RuntimeError):
    pass


class InferenceProvider(Protocol):
    def capabilities(self) -> ProviderCapabilities: ...
    def complete(self, request: InferenceRequest) -> InferenceResponse: ...
    def estimate_max_cost(self, request: InferenceRequest) -> int: ...
    def price_usage(self, usage: InferenceUsage) -> int: ...
    def model_for(self, role: str) -> str: ...
