import time

import httpx

from fynryx_contracts import (
    InferenceResponse,
    InferenceUsage,
    ProviderCapabilities,
)

from inference.base import ProviderError


class OpenAICompatibleProvider:
    def __init__(self, base_url, api_key, models, pricing, capabilities=None):
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=60,
        )
        self._models = models
        self._pricing = pricing
        self._capabilities = capabilities or ProviderCapabilities(
            tool_calling=True,
            structured_output=True,
            vision=False,
            max_context=128000,
        )

    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    def model_for(self, role: str) -> str:
        return self._models[role]

    def estimate_max_cost(self, request) -> int:
        output = request.max_output_tokens or 1000
        return output * self._pricing["output"]

    def price_usage(self, usage) -> int:
        return usage.input_tokens * self._pricing["input"] + usage.output_tokens * self._pricing["output"]

    def complete(self, request):
        if request.images and not self._capabilities.vision:
            from inference.base import UnsupportedCapability

            raise UnsupportedCapability("vision is not supported by this provider")

        payload = {
            "model": request.model,
            "messages": request.messages,
            "max_tokens": request.max_output_tokens or 1000,
        }
        if request.tools and self._capabilities.tool_calling:
            payload["tools"] = request.tools
        if request.response_format and self._capabilities.structured_output:
            payload["response_format"] = request.response_format

        last_error = None
        for attempt in range(3):
            try:
                response = self._client.post("/chat/completions", json=payload)
                response.raise_for_status()
                return self._parse(response.json())
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt == 2:
                    break
                time.sleep(2**attempt)
        raise ProviderError(str(last_error))

    @staticmethod
    def _parse(data):
        choice = data["choices"][0]
        message = choice.get("message", {})
        usage = data.get("usage", {})
        return InferenceResponse(
            content=message.get("content") or "",
            tool_calls=message.get("tool_calls") or [],
            usage=InferenceUsage(
                input_tokens=usage.get("prompt_tokens", 0),
                output_tokens=usage.get("completion_tokens", 0),
            ),
            finish_reason=choice.get("finish_reason"),
        )
