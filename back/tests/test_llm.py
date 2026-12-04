"""OpenAI provider adapter tests; they never make a network request."""
import asyncio
import pytest

from app.llm import LLMClient, LLMNotConfiguredError


class FakeResponses:
    def __init__(self) -> None:
        self.request: dict[str, object] | None = None

    async def create(self, **kwargs):
        self.request = kwargs
        return type("Response", (), {"output_text": "Grounded candidate"})()


class FakeOpenAI:
    def __init__(self) -> None:
        self.responses = FakeResponses()


class FakeCompletions:
    def __init__(self) -> None:
        self.request: dict[str, object] | None = None

    async def create(self, **kwargs):
        self.request = kwargs
        message = type("Message", (), {"content": "Sovereign candidate"})()
        return type("Response", (), {"choices": [type("Choice", (), {"message": message})()]})()


class FakeSovereign:
    def __init__(self) -> None:
        self.chat = type("Chat", (), {"completions": FakeCompletions()})()


class SlowCompletions:
    async def create(self, **kwargs):
        await asyncio.sleep(0.02)


class SlowSovereign:
    def __init__(self) -> None:
        self.chat = type("Chat", (), {"completions": SlowCompletions()})()


@pytest.mark.asyncio
async def test_unconfigured_client_refuses_to_call_provider() -> None:
    client = LLMClient(api_key="", model="test-model", provider="sovereign")

    assert not client.is_configured
    with pytest.raises(LLMNotConfiguredError, match="not configured"):
        await client.generate("Hello")


@pytest.mark.asyncio
async def test_configured_openai_client_uses_responses_api_with_model_and_instructions() -> None:
    fake = FakeOpenAI()
    client = LLMClient(api_key="test-key", model="test-model", provider="openai", client=fake)

    result = await client.generate("Visitor question", system_prompt="Use approved evidence only.")

    assert client.is_configured
    assert fake.responses.request == {
        "model": "test-model",
        "input": "Visitor question",
        "instructions": "Use approved evidence only.",
    }
    assert result == {"content": "Grounded candidate", "model": "test-model"}


@pytest.mark.asyncio
async def test_configured_sovereign_client_uses_chat_completions_with_approved_prompt() -> None:
    fake = FakeSovereign()
    client = LLMClient(api_key="test-key", model="SovereignEG/Qwen3.8-27B-FP8", provider="sovereign", client=fake)

    result = await client.generate("Visitor question", system_prompt="Use approved evidence only.")

    assert fake.chat.completions.request == {
        "model": "SovereignEG/Qwen3.8-27B-FP8",
        "messages": [
            {"role": "system", "content": "Use approved evidence only."},
            {"role": "user", "content": "Visitor question"},
        ],
    }
    assert result == {"content": "Sovereign candidate", "model": "SovereignEG/Qwen3.8-27B-FP8"}


@pytest.mark.asyncio
async def test_provider_call_times_out_at_configured_deadline() -> None:
    client = LLMClient(
        api_key="test-key", model="test-model", provider="sovereign",
        client=SlowSovereign(), timeout_seconds=0.001,
    )

    with pytest.raises(asyncio.TimeoutError):
        await client.generate("Approved excerpt")
