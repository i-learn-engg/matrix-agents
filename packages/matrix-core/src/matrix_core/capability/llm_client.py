"""LLMClient Protocol and LiteLLM production implementation.

P19: All LLM calls must go through the injected LLMClient instance.
No agent may import litellm directly (enforced by ruff/CI).
"""

import asyncio
import os
from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMClient(Protocol):
    """Protocol satisfied by LiteLLMClient (prod) and FakeLLMClient (tests).

    P20: base_agent.py owns all retry logic; LiteLLMClient uses num_retries=0.
    Story 1.6 upgrades this to return LLMResponse with token counts.
    """

    async def complete(self, messages: list[dict[str, str]], **kwargs: object) -> str:
        """Send messages to the LLM and return the response content string.

        Args:
            messages: list of {"role": "system|user|assistant", "content": str}
            **kwargs: forwarded to the underlying client (e.g. temperature, max_tokens)

        Returns:
            Response content as a plain string.
        """
        ...


class LiteLLMClient:
    """Production LLM client backed by LiteLLM.

    num_retries=0: base_agent.py owns all retry logic exclusively (P20).
    Model is read from MATRIX_MODEL env var (default: claude-sonnet-4-6).
    Story 1.6 expands this to full LLMResponse with token tracking.
    """

    async def complete(self, messages: list[dict[str, str]], **kwargs: object) -> str:
        import litellm  # deferred: not all callers need this at import time

        model = os.environ.get("MATRIX_MODEL") or "claude-sonnet-4-6"

        def _call() -> str:
            response = litellm.completion(
                model=model,
                messages=messages,
                num_retries=0,
                **kwargs,
            )
            if not response.choices:
                raise ValueError("LLM returned empty choices list")
            content = response.choices[0].message.content
            if content is None:
                raise ValueError("LLM returned None content")
            return str(content)

        return await asyncio.to_thread(_call)
