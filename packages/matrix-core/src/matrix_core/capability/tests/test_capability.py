"""Unit tests for matrix_core.capability (LLMClient, FakeLLMClient, StackToolingAdapter)."""

import pytest

from matrix_core.capability import FakeLLMClient, LiteLLMClient, LLMClient, StackToolingAdapter

# ---------------------------------------------------------------------------
# LLMClient Protocol structural tests
# ---------------------------------------------------------------------------


def test_fake_llm_client_satisfies_protocol() -> None:
    fake = FakeLLMClient(responses=["hello"])
    assert isinstance(fake, LLMClient)


def test_litellm_client_satisfies_protocol() -> None:
    client = LiteLLMClient()
    assert isinstance(client, LLMClient)


# ---------------------------------------------------------------------------
# FakeLLMClient correctness (strict=True, default)
# ---------------------------------------------------------------------------


async def test_fake_returns_queued_responses_in_order() -> None:
    fake = FakeLLMClient(responses=["first", "second"])
    msgs = [{"role": "user", "content": "hi"}]
    assert await fake.complete(msgs) == "first"
    assert await fake.complete(msgs) == "second"


async def test_fake_tracks_call_count() -> None:
    fake = FakeLLMClient(responses=["a", "b", "c"])
    msgs = [{"role": "user", "content": "x"}]
    await fake.complete(msgs)
    await fake.complete(msgs)
    assert fake.call_count == 2


async def test_fake_records_messages_passed() -> None:
    fake = FakeLLMClient(responses=["ok"])
    msgs = [{"role": "system", "content": "you are helpful"}, {"role": "user", "content": "hi"}]
    await fake.complete(msgs)
    assert fake.calls[0] == msgs


async def test_fake_raises_on_exhausted_responses() -> None:
    fake = FakeLLMClient(responses=["only one"])
    msgs = [{"role": "user", "content": "hi"}]
    await fake.complete(msgs)
    with pytest.raises(ValueError, match="exhausted"):
        await fake.complete(msgs)


# ---------------------------------------------------------------------------
# FakeLLMClient strict validation
# ---------------------------------------------------------------------------


async def test_fake_strict_rejects_empty_messages_list() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="must not be empty"):
        await fake.complete([])


async def test_fake_strict_rejects_missing_role() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="missing 'role'"):
        await fake.complete([{"content": "hi"}])


async def test_fake_strict_rejects_missing_content() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="missing 'content'"):
        await fake.complete([{"role": "user"}])


async def test_fake_strict_rejects_invalid_role() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="invalid role"):
        await fake.complete([{"role": "bot", "content": "hi"}])


async def test_fake_strict_rejects_empty_content() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="non-empty"):
        await fake.complete([{"role": "user", "content": ""}])


async def test_fake_strict_rejects_whitespace_only_content() -> None:
    fake = FakeLLMClient(responses=["ok"])
    with pytest.raises(AssertionError, match="non-empty"):
        await fake.complete([{"role": "user", "content": "   "}])


async def test_fake_non_strict_skips_validation() -> None:
    fake = FakeLLMClient(responses=["ok"], strict=False)
    result = await fake.complete([{"role": "bot", "content": ""}])
    assert result == "ok"


# ---------------------------------------------------------------------------
# StackToolingAdapter Protocol structural test
# ---------------------------------------------------------------------------


def test_stack_tooling_adapter_is_runtime_checkable() -> None:
    class MinimalAdapter:
        def detect_test_command(self, project_root: str) -> list[str]:
            return []

        def run_tests(self, project_root: str) -> tuple[int, str]:
            return (0, "")

        def run_lint(self, project_root: str) -> tuple[int, str]:
            return (0, "")

        def build(self, project_root: str) -> tuple[int, str]:
            return (0, "")

        def scaffold(self, project_root: str, template: str) -> None:
            pass

        def declared_tooling_workspace(self, project_root: str) -> list[str]:
            return ["target/"]

    adapter = MinimalAdapter()
    assert isinstance(adapter, StackToolingAdapter)
