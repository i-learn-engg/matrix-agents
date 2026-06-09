"""FakeLLMClient: test double for LLMClient Protocol.

Lives in capability/ (not agents/) so that matrix-cli tests and stack
adapters can import it without dev-dependency gymnastics.

Usage in agent tests:
    from matrix_core.capability import FakeLLMClient

    async def test_my_agent():
        fake = FakeLLMClient(responses=["response text"], strict=True)
        agent = MyAgent(llm=fake)
        ...
        assert fake.call_count == 1
"""


class FakeLLMClient:
    """Deterministic async test double. strict=True is required for all agent tests.

    strict=True validates message shape: messages must be non-empty; roles must be
    system/user/assistant; content must be a non-empty, non-whitespace string.
    Catches malformed prompt construction early.
    """

    def __init__(self, responses: list[str], strict: bool = True) -> None:
        self._responses = list(responses)
        self.strict = strict
        self.calls: list[list[dict[str, str]]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    async def complete(self, messages: list[dict[str, str]], **kwargs: object) -> str:
        if self.strict:
            self._validate_message_shape(messages)
        self.calls.append(messages)
        if not self._responses:
            raise ValueError(
                f"FakeLLMClient: exhausted queued responses after {self.call_count} call(s)"
            )
        return self._responses.pop(0)

    def _validate_message_shape(self, messages: list[dict[str, str]]) -> None:
        if not messages:
            raise AssertionError("messages list must not be empty")
        valid_roles = {"system", "user", "assistant"}
        for i, msg in enumerate(messages):
            if "role" not in msg:
                raise AssertionError(f"Message[{i}] missing 'role': {msg}")
            if "content" not in msg:
                raise AssertionError(f"Message[{i}] missing 'content': {msg}")
            if msg["role"] not in valid_roles:
                raise AssertionError(
                    f"Message[{i}] invalid role '{msg['role']}'; must be one of {valid_roles}"
                )
            if not isinstance(msg["content"], str) or not msg["content"].strip():
                raise AssertionError(
                    f"Message[{i}] content must be non-empty, non-whitespace string, "
                    f"got: {msg['content']!r}"
                )
