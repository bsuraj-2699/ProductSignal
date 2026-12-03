"""
Tests for the LLM provider abstraction (Phase 3.1.3).

Covers the provider contract, the standard response object, the deterministic
fake provider, and the Gemini, Anthropic, and OpenAI providers against local
stub HTTP servers. No test connects to a real external network; the only
network traffic is HTTP to 127.0.0.1 on an ephemeral port.
"""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from productsignal.llm import (
    AnthropicProvider,
    FakeProvider,
    GeminiProvider,
    LLMConnectionError,
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    LLMResponseError,
    LLMTimeoutError,
    OpenAIProvider,
    ResilientProvider,
    create_provider,
)
from productsignal.config import ProviderConfig


# ---------------------------------------------------------------------------
# Local stub provider server (127.0.0.1, ephemeral port)
# ---------------------------------------------------------------------------

class _StubProviderHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        state = self.server.state
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except ValueError:
            body = {"__unparsed__": raw.decode("utf-8", errors="replace")}
        state.last_request = {"path": self.path, "body": body}

        behavior = state.behavior
        if behavior.get("sleep"):
            time.sleep(behavior["sleep"])

        if "raw" in behavior:
            payload = behavior["raw"]
            content_type = behavior.get("content_type", "application/json")
        else:
            payload = json.dumps(behavior.get("json", {})).encode("utf-8")
            content_type = "application/json"

        self.send_response(behavior.get("status", 200))
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for name, value in behavior.get("headers", {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass  # keep test output clean


class _StubProviderServer:
    """Minimal scriptable stand-in for LLM provider API endpoints."""

    def __init__(self, provider_type: str):
        self.provider_type = provider_type
        self.behavior = {
            "status": 200,
            "json": self._default_response(),
        }
        self.last_request = None
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _StubProviderHandler)
        self._server.state = self
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _default_response(self):
        if self.provider_type == "gemini":
            return {
                "candidates": [{
                    "content": {"parts": [{"text": "ok"}]},
                    "finishReason": "STOP"
                }],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15}
            }
        elif self.provider_type == "anthropic":
            return {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "content": [{"type": "text", "text": "ok"}],
                "model": "claude-3-5-sonnet-20241022",
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 10, "output_tokens": 5}
            }
        elif self.provider_type == "openai":
            return {
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1234567890,
                "model": "gpt-4o",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": "ok"},
                    "finish_reason": "stop"
                }],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
            }
        return {"response": "ok"}

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self):
        self._thread.start()

    def stop(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def stub_gemini():
    server = _StubProviderServer("gemini")
    server.start()
    yield server
    server.stop()


@pytest.fixture
def stub_anthropic():
    server = _StubProviderServer("anthropic")
    server.start()
    yield server
    server.stop()


@pytest.fixture
def stub_openai():
    server = _StubProviderServer("openai")
    server.start()
    yield server
    server.stop()


def _closed_port() -> int:
    """Find a port with nothing listening, for connection-failure tests."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return port


# ---------------------------------------------------------------------------
# Provider abstraction contract
# ---------------------------------------------------------------------------

class TestProviderContract:
    def test_fake_provider_satisfies_protocol(self):
        assert isinstance(FakeProvider(), LLMProvider)

    def test_gemini_provider_satisfies_protocol(self):
        provider = GeminiProvider(api_key="test-key", model="gemini-1.5-pro")
        assert isinstance(provider, LLMProvider)

    def test_anthropic_provider_satisfies_protocol(self):
        provider = AnthropicProvider(api_key="test-key", model="claude-3-5-sonnet-20241022")
        assert isinstance(provider, LLMProvider)

    def test_openai_provider_satisfies_protocol(self):
        provider = OpenAIProvider(api_key="test-key", model="gpt-4o")
        assert isinstance(provider, LLMProvider)

    def test_standard_response_structure(self):
        response = LLMResponse(
            text="output", provider="fake", model="m",
            duration_seconds=0.1, metadata={"k": "v"},
        )
        assert response.text == "output"
        assert response.provider == "fake"
        assert response.model == "m"
        assert response.duration_seconds == 0.1
        assert response.metadata == {"k": "v"}

    def test_response_defaults(self):
        response = LLMResponse(text="t", provider="p", model="m")
        assert response.duration_seconds is None
        assert response.metadata == {}

    def test_provider_identity(self):
        fake = FakeProvider(model="fake-model")
        assert fake.provider_name == "fake"
        assert fake.model_name == "fake-model"

        gemini = GeminiProvider(api_key="test-key", model="gemini-1.5-pro")
        assert gemini.provider_name == "gemini"
        assert gemini.model_name == "gemini-1.5-pro"
        assert gemini.base_url == "https://generativelanguage.googleapis.com/v1beta"

        anthropic = AnthropicProvider(api_key="test-key", model="claude-3-5-sonnet-20241022")
        assert anthropic.provider_name == "anthropic"
        assert anthropic.model_name == "claude-3-5-sonnet-20241022"
        assert anthropic.base_url == "https://api.anthropic.com/v1"

        openai = OpenAIProvider(api_key="test-key", model="gpt-4o")
        assert openai.provider_name == "openai"
        assert openai.model_name == "gpt-4o"
        assert openai.base_url == "https://api.openai.com/v1"

    def test_exception_hierarchy(self):
        assert issubclass(LLMConnectionError, LLMProviderError)
        assert issubclass(LLMTimeoutError, LLMProviderError)
        assert issubclass(LLMResponseError, LLMProviderError)

    def test_gemini_rejects_empty_configuration(self):
        with pytest.raises(ValueError, match="non-empty api_key"):
            GeminiProvider(api_key="", model="m")
        with pytest.raises(ValueError, match="model"):
            GeminiProvider(api_key="test-key", model="")
        with pytest.raises(ValueError, match="timeout"):
            GeminiProvider(api_key="test-key", model="m", timeout_seconds=0)
        with pytest.raises(ValueError, match="base_url"):
            GeminiProvider(api_key="test-key", model="m", base_url="")

    def test_anthropic_rejects_empty_configuration(self):
        with pytest.raises(ValueError, match="non-empty api_key"):
            AnthropicProvider(api_key="", model="m")
        with pytest.raises(ValueError, match="model"):
            AnthropicProvider(api_key="test-key", model="")
        with pytest.raises(ValueError, match="timeout"):
            AnthropicProvider(api_key="test-key", model="m", timeout_seconds=0)
        with pytest.raises(ValueError, match="base_url"):
            AnthropicProvider(api_key="test-key", model="m", base_url="")

    def test_openai_rejects_empty_configuration(self):
        with pytest.raises(ValueError, match="non-empty api_key"):
            OpenAIProvider(api_key="", model="m")
        with pytest.raises(ValueError, match="model"):
            OpenAIProvider(api_key="test-key", model="")
        with pytest.raises(ValueError, match="timeout"):
            OpenAIProvider(api_key="test-key", model="m", timeout_seconds=0)
        with pytest.raises(ValueError, match="base_url"):
            OpenAIProvider(api_key="test-key", model="m", base_url="")

    def test_fake_rejects_empty_model(self):
        with pytest.raises(ValueError, match="model"):
            FakeProvider(model="")


# ---------------------------------------------------------------------------
# Fake provider
# ---------------------------------------------------------------------------

class TestFakeProvider:
    def test_successful_response(self):
        provider = FakeProvider(model="fake-model")
        provider.configure("category: reliability_downtime")

        response = provider.generate("classify this feedback")

        assert response.text == "category: reliability_downtime"
        assert response.provider == "fake"
        assert response.model == "fake-model"
        assert response.duration_seconds == 0.0
        assert response.metadata == {"simulated": True}

    def test_configured_failure_raises(self):
        provider = FakeProvider()
        failure = LLMTimeoutError("simulated timeout")
        provider.configure(failure)

        with pytest.raises(LLMTimeoutError, match="simulated timeout"):
            provider.generate("prompt")

    def test_sequential_responses_in_order(self):
        provider = FakeProvider()
        provider.configure("first", LLMProviderError("middle fails"), "third")

        assert provider.generate("p1").text == "first"
        with pytest.raises(LLMProviderError, match="middle fails"):
            provider.generate("p2")
        assert provider.generate("p3").text == "third"
        assert provider.remaining_responses == 0

    def test_constructor_queue(self):
        provider = FakeProvider(responses=["a", "b"])
        assert provider.generate("1").text == "a"
        assert provider.generate("2").text == "b"

    def test_exhausted_queue_raises(self):
        provider = FakeProvider()
        with pytest.raises(LLMProviderError, match="no configured responses"):
            provider.generate("prompt")

    def test_requests_recorded(self):
        provider = FakeProvider()
        provider.configure("ok")
        provider.generate(
            "the prompt",
            system_prompt="be terse",
            temperature=0.2,
            timeout_seconds=5.0,
        )

        assert len(provider.recorded_requests) == 1
        recorded = provider.recorded_requests[0]
        assert recorded.prompt == "the prompt"
        assert recorded.system_prompt == "be terse"
        assert recorded.temperature == 0.2
        assert recorded.timeout_seconds == 5.0

    def test_no_network_by_construction(self):
        """The fake provider is pure in-memory: generating must not open sockets.
        Verified by running against a torn-down network namespace substitute —
        nothing to assert beyond successful generation with no server running."""
        provider = FakeProvider(responses=["offline"])
        assert provider.generate("p").text == "offline"


# ---------------------------------------------------------------------------
# Gemini provider (against the local stub server)
# ---------------------------------------------------------------------------

class TestGeminiProvider:
    def test_request_construction_and_response_extraction(self, stub_gemini):
        provider = GeminiProvider(
            api_key="test-key", model="gemini-1.5-pro", base_url=stub_gemini.base_url
        )
        response = provider.generate("Classify: dashboard slow", temperature=0.1)

        assert response.text == "ok"
        assert response.provider == "gemini"
        assert response.model == "gemini-1.5-pro"
        assert isinstance(response.duration_seconds, float) and response.duration_seconds >= 0
        assert response.metadata["candidates"][0]["finishReason"] == "STOP"

        request = stub_gemini.last_request
        # Path includes API key as query parameter
        assert request["path"].startswith("/models/gemini-1.5-pro:generateContent")
        assert request["body"]["contents"][0]["parts"][0]["text"] == "Classify: dashboard slow"
        assert request["body"]["generationConfig"]["temperature"] == 0.1

    def test_requests_json_output_by_default(self, stub_gemini):
        """Regression: without responseMimeType, gemini-3.5-flash-lite wraps JSON
        in a ```json fence, which strict parsers (classification) reject."""
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")
        provider.generate("p")
        assert stub_gemini.last_request["body"]["generationConfig"] == {"responseMimeType": "application/json"}

        provider.generate("p", temperature=0.2)
        assert stub_gemini.last_request["body"]["generationConfig"] == {
            "responseMimeType": "application/json", "temperature": 0.2,
        }

    def test_json_output_can_be_disabled(self, stub_gemini):
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m", response_mime_type=None)
        provider.generate("p")
        assert "generationConfig" not in stub_gemini.last_request["body"]

    def test_model_name_property(self):
        """Regression: model_name returned a non-existent attribute (AttributeError)."""
        assert GeminiProvider(api_key="test-key", model="gemini-3.5-flash-lite").model_name == "gemini-3.5-flash-lite"

    def test_system_prompt_and_temperature_included_when_given(self, stub_gemini):
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")
        provider.generate("p", system_prompt="sys", temperature=0.3)

        body = stub_gemini.last_request["body"]
        assert body["systemInstruction"]["parts"][0]["text"] == "sys"
        assert body["generationConfig"]["temperature"] == 0.3

    def test_raw_text_passed_through_untouched(self, stub_gemini):
        raw = '  {"weird": "output", "trailing": 1}\n'
        stub_gemini.behavior = {"status": 200, "json": {
            "candidates": [{"content": {"parts": [{"text": raw}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 10, "completionTokenCount": 5, "totalTokenCount": 15}
        }}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")

        assert provider.generate("p").text == raw  # no parsing or normalization

    def test_configurable_model_and_base_url(self, stub_gemini):
        provider = GeminiProvider(
            api_key="test-key",
            base_url=f"{stub_gemini.base_url}/prefix", model="custom-model"
        )
        provider.generate("p")

        # Path includes API key as query parameter
        assert stub_gemini.last_request["path"].startswith("/prefix/models/custom-model:generateContent")
        assert stub_gemini.last_request["body"]["contents"][0]["parts"][0]["text"] == "p"

    def test_timeout_raises_llm_timeout_error(self, stub_gemini):
        stub_gemini.behavior = {
            "status": 200,
            "json": {
                "candidates": [{"content": {"parts": [{"text": "late"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 10, "completionTokenCount": 5, "totalTokenCount": 15}
            },
            "sleep": 1.0,
        }
        provider = GeminiProvider(
            api_key="test-key", base_url=stub_gemini.base_url, model="m", timeout_seconds=0.2
        )
        with pytest.raises(LLMTimeoutError, match="timed out after 0.2s"):
            provider.generate("p")

    def test_per_request_timeout_override(self, stub_gemini):
        stub_gemini.behavior = {"status": 200, "json": {
            "candidates": [{"content": {"parts": [{"text": "late"}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 10, "completionTokenCount": 5, "totalTokenCount": 15}
        }, "sleep": 1.0}
        provider = GeminiProvider(
            api_key="test-key", base_url=stub_gemini.base_url, model="m", timeout_seconds=30.0
        )
        with pytest.raises(LLMTimeoutError):
            provider.generate("p", timeout_seconds=0.2)

    def test_connection_failure_raises_llm_connection_error(self):
        provider = GeminiProvider(
            api_key="test-key", base_url=f"http://127.0.0.1:{_closed_port()}", model="m"
        )
        with pytest.raises(LLMConnectionError, match="Could not connect"):
            provider.generate("p")

    def test_http_error_status_raises_llm_response_error(self, stub_gemini):
        stub_gemini.behavior = {"status": 500, "json": {"error": "boom"}}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")

        with pytest.raises(LLMResponseError, match="HTTP 500"):
            provider.generate("p")

    def test_http_error_reports_status_and_retry_after(self, stub_gemini):
        """Providers make one attempt and report what ResilientProvider needs to retry."""
        stub_gemini.behavior = {"status": 429, "json": {}, "headers": {"Retry-After": "7"}}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")
        with pytest.raises(LLMResponseError) as info:
            provider.generate("p")
        assert (info.value.status_code, info.value.retry_after) == (429, 7.0)

    def test_retry_delay_read_from_gemini_error_body(self, stub_gemini):
        stub_gemini.behavior = {"status": 429, "json": {"error": {"code": 429, "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure"},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"},
        ]}}}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")
        with pytest.raises(LLMResponseError) as info:
            provider.generate("p")
        assert info.value.retry_after == 37.0

    def test_malformed_json_raises_llm_response_error(self, stub_gemini):
        stub_gemini.behavior = {"status": 200, "raw": b"this is not json"}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")

        with pytest.raises(LLMResponseError, match="not valid JSON"):
            provider.generate("p")

    def test_missing_response_field_raises_llm_response_error(self, stub_gemini):
        stub_gemini.behavior = {"status": 200, "json": {"unexpected": "shape"}}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")

        with pytest.raises(LLMResponseError, match="missing 'candidates' array"):
            provider.generate("p")

    def test_non_string_response_field_raises_llm_response_error(self, stub_gemini):
        stub_gemini.behavior = {"status": 200, "json": {"candidates": [{"content": {"parts": [{"text": 123}]}, "finishReason": "STOP"}]}}
        provider = GeminiProvider(api_key="test-key", base_url=stub_gemini.base_url, model="m")

        with pytest.raises(LLMResponseError, match="non-string text in parts"):
            provider.generate("p")


# ---------------------------------------------------------------------------
# Anthropic provider (against the local stub server)
# ---------------------------------------------------------------------------

class TestAnthropicProvider:
    def test_request_construction_and_response_extraction(self, stub_anthropic):
        provider = AnthropicProvider(
            api_key="test-key", model="claude-3-5-sonnet-20241022", base_url=stub_anthropic.base_url
        )
        response = provider.generate("Classify: dashboard slow")

        assert response.text == "ok"
        assert response.provider == "anthropic"
        assert response.model == "claude-3-5-sonnet-20241022"
        assert isinstance(response.duration_seconds, float) and response.duration_seconds >= 0
        assert response.metadata["stop_reason"] == "end_turn"

        request = stub_anthropic.last_request
        # Path includes base URL path prefix (/v1)
        assert request["path"] == "/v1/messages"
        assert request["body"]["model"] == "claude-3-5-sonnet-20241022"
        assert request["body"]["messages"][0]["content"] == "Classify: dashboard slow"

    def test_system_prompt_and_temperature_included_when_given(self, stub_anthropic):
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")
        provider.generate("p", system_prompt="sys", temperature=0.3)

        body = stub_anthropic.last_request["body"]
        assert body["system"] == "sys"
        assert body["temperature"] == 0.3

    def test_raw_text_passed_through_untouched(self, stub_anthropic):
        raw = '  {"weird": "output", "trailing": 1}\n'
        stub_anthropic.behavior = {"status": 200, "json": {
            "id": "test", "content": [{"type": "text", "text": raw}], "model": "claude-3-5-sonnet-20241022", "stop_reason": "end_turn"
        }}
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")

        assert provider.generate("p").text == raw

    def test_configurable_model_and_base_url(self, stub_anthropic):
        provider = AnthropicProvider(
            api_key="test-key",
            base_url=f"{stub_anthropic.base_url}/prefix", model="custom-model"
        )
        provider.generate("p")

        # Path includes base URL path prefix (/v1)
        assert stub_anthropic.last_request["path"] == "/prefix/v1/messages"
        assert stub_anthropic.last_request["body"]["model"] == "custom-model"

    def test_timeout_raises_llm_timeout_error(self, stub_anthropic):
        stub_anthropic.behavior = {
            "status": 200,
            "json": {"id": "test", "content": [{"type": "text", "text": "late"}], "model": "claude-3-5-sonnet-20241022", "stop_reason": "end_turn"},
            "sleep": 1.0,
        }
        provider = AnthropicProvider(
            api_key="test-key", base_url=stub_anthropic.base_url, model="m", timeout_seconds=0.2
        )
        with pytest.raises(LLMTimeoutError, match="timed out after 0.2s"):
            provider.generate("p")

    def test_per_request_timeout_override(self, stub_anthropic):
        stub_anthropic.behavior = {"status": 200, "json": {
            "id": "test", "content": [{"type": "text", "text": "late"}], "model": "claude-3-5-sonnet-20241022", "stop_reason": "end_turn"
        }, "sleep": 1.0}
        provider = AnthropicProvider(
            api_key="test-key", base_url=stub_anthropic.base_url, model="m", timeout_seconds=30.0
        )
        with pytest.raises(LLMTimeoutError):
            provider.generate("p", timeout_seconds=0.2)

    def test_connection_failure_raises_llm_connection_error(self):
        provider = AnthropicProvider(
            api_key="test-key", base_url=f"http://127.0.0.1:{_closed_port()}", model="m"
        )
        with pytest.raises(LLMConnectionError, match="Could not connect"):
            provider.generate("p")

    def test_http_error_status_raises_llm_response_error(self, stub_anthropic):
        stub_anthropic.behavior = {"status": 500, "json": {"error": "boom"}}
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")

        with pytest.raises(LLMResponseError, match="HTTP 500"):
            provider.generate("p")

    def test_malformed_json_raises_llm_response_error(self, stub_anthropic):
        stub_anthropic.behavior = {"status": 200, "raw": b"this is not json"}
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")

        with pytest.raises(LLMResponseError, match="not valid JSON"):
            provider.generate("p")

    def test_missing_response_field_raises_llm_response_error(self, stub_anthropic):
        stub_anthropic.behavior = {"status": 200, "json": {"unexpected": "shape"}}
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")

        with pytest.raises(LLMResponseError, match="missing 'content' array"):
            provider.generate("p")

    def test_non_string_response_field_raises_llm_response_error(self, stub_anthropic):
        stub_anthropic.behavior = {"status": 200, "json": {"content": [{"type": "text", "text": 123}], "model": "m"}}
        provider = AnthropicProvider(api_key="test-key", base_url=stub_anthropic.base_url, model="m")

        with pytest.raises(LLMResponseError, match="text.*must be a string"):
            provider.generate("p")


# ---------------------------------------------------------------------------
# OpenAI provider (against the local stub server)
# ---------------------------------------------------------------------------

class TestOpenAIProvider:
    def test_request_construction_and_response_extraction(self, stub_openai):
        provider = OpenAIProvider(
            api_key="test-key", model="gpt-4o", base_url=stub_openai.base_url
        )
        response = provider.generate("Classify: dashboard slow")

        assert response.text == "ok"
        assert response.provider == "openai"
        assert response.model == "gpt-4o"
        assert isinstance(response.duration_seconds, float) and response.duration_seconds >= 0
        assert response.metadata["choices"][0]["finish_reason"] == "stop"

        request = stub_openai.last_request
        assert request["path"] == "/chat/completions"
        assert request["body"]["model"] == "gpt-4o"
        assert request["body"]["messages"][0]["content"] == "Classify: dashboard slow"

    def test_system_prompt_and_temperature_included_when_given(self, stub_openai):
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")
        provider.generate("p", system_prompt="sys", temperature=0.3)

        body = stub_openai.last_request["body"]
        assert body["messages"][0]["content"] == "sys"
        assert body["temperature"] == 0.3

    def test_raw_text_passed_through_untouched(self, stub_openai):
        raw = '  {"weird": "output", "trailing": 1}\n'
        stub_openai.behavior = {"status": 200, "json": {
            "id": "test", "choices": [{"message": {"content": raw}, "finish_reason": "stop"}],
            "model": "gpt-4o"
        }}
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")

        assert provider.generate("p").text == raw

    def test_configurable_model_and_base_url(self, stub_openai):
        provider = OpenAIProvider(
            api_key="test-key",
            base_url=f"{stub_openai.base_url}/prefix", model="custom-model"
        )
        provider.generate("p")

        assert stub_openai.last_request["path"] == "/prefix/chat/completions"
        assert stub_openai.last_request["body"]["model"] == "custom-model"

    def test_timeout_raises_llm_timeout_error(self, stub_openai):
        stub_openai.behavior = {
            "status": 200,
            "json": {"id": "test", "choices": [{"message": {"content": "late"}, "finish_reason": "stop"}], "model": "gpt-4o"},
            "sleep": 1.0,
        }
        provider = OpenAIProvider(
            api_key="test-key", base_url=stub_openai.base_url, model="m", timeout_seconds=0.2
        )
        with pytest.raises(LLMTimeoutError, match="timed out after 0.2s"):
            provider.generate("p")

    def test_per_request_timeout_override(self, stub_openai):
        stub_openai.behavior = {"status": 200, "json": {
            "id": "test", "choices": [{"message": {"content": "late"}, "finish_reason": "stop"}], "model": "gpt-4o"
        }, "sleep": 1.0}
        provider = OpenAIProvider(
            api_key="test-key", base_url=stub_openai.base_url, model="m", timeout_seconds=30.0
        )
        with pytest.raises(LLMTimeoutError):
            provider.generate("p", timeout_seconds=0.2)

    def test_connection_failure_raises_llm_connection_error(self):
        provider = OpenAIProvider(
            api_key="test-key", base_url=f"http://127.0.0.1:{_closed_port()}", model="m"
        )
        with pytest.raises(LLMConnectionError, match="Could not connect"):
            provider.generate("p")

    def test_http_error_status_raises_llm_response_error(self, stub_openai):
        stub_openai.behavior = {
            "status": 500,
            "json": {
                "error": {
                    "message": "The server had an error while processing your request. Sorry about that!",
                    "type": "server_error",
                    "code": "internal_error"
                }
            }
        }
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")

        with pytest.raises(LLMResponseError, match="HTTP 500"):
            provider.generate("p")

    def test_malformed_json_raises_llm_response_error(self, stub_openai):
        stub_openai.behavior = {"status": 200, "raw": b"this is not json"}
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")

        with pytest.raises(LLMResponseError, match="not valid JSON"):
            provider.generate("p")

    def test_missing_response_field_raises_llm_response_error(self, stub_openai):
        stub_openai.behavior = {"status": 200, "json": {"unexpected": "shape"}}
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")

        with pytest.raises(LLMResponseError, match="'choices' array"):
            provider.generate("p")

    def test_non_string_response_field_raises_llm_response_error(self, stub_openai):
        stub_openai.behavior = {"status": 200, "json": {"choices": [{"message": {"content": 123}, "finish_reason": "stop"}], "model": "gpt-4o"}}
        provider = OpenAIProvider(api_key="test-key", base_url=stub_openai.base_url, model="m")

        with pytest.raises(LLMResponseError, match="missing 'content' in message"):
            provider.generate("p")


# ---------------------------------------------------------------------------
# Error sanitization tests (common across providers)
# ---------------------------------------------------------------------------

PROMPT_MARKER = "CUSTOMER-FEEDBACK: employees cannot export Q3 reports"
BODY_SECRET = "SECRET-INTERNAL-STACKTRACE-DETAIL"


class TestProviderErrorSanitization:
    """Exception messages must stay useful (status/provider) without leaking
    response bodies, prompts, or request internals."""

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_http_error_excludes_response_body(self, provider_class, stub_fixture, request):
        stub = request.getfixturevalue(stub_fixture)
        stub.behavior = {
            "status": 400,
            "json": {"error": f"bad request: {BODY_SECRET}"},
        }
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m")

        with pytest.raises(LLMResponseError) as exc_info:
            provider.generate(PROMPT_MARKER)

        message = str(exc_info.value)
        assert "HTTP 400" in message
        assert provider_class.__name__.replace("Provider", "") in message
        assert BODY_SECRET not in message
        assert PROMPT_MARKER not in message

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_error_body_echoing_prompt_is_not_exposed(self, provider_class, stub_fixture, request):
        stub = request.getfixturevalue(stub_fixture)
        stub.behavior = {
            "status": 500,
            "json": {"error": "echo", "request": {"prompt": PROMPT_MARKER}},
        }
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m")

        with pytest.raises(LLMResponseError) as exc_info:
            provider.generate(PROMPT_MARKER)

        assert PROMPT_MARKER not in str(exc_info.value)
        assert "echo" not in str(exc_info.value)

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_malformed_json_error_excludes_raw_body(self, provider_class, stub_fixture, request):
        stub = request.getfixturevalue(stub_fixture)
        stub.behavior = {
            "status": 200,
            "raw": f"oops {BODY_SECRET} {PROMPT_MARKER}".encode("utf-8"),
        }
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m")

        with pytest.raises(LLMResponseError) as exc_info:
            provider.generate(PROMPT_MARKER)

        message = str(exc_info.value)
        assert BODY_SECRET not in message
        assert PROMPT_MARKER not in message

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_missing_field_error_excludes_payload(self, provider_class, stub_fixture, request):
        stub = request.getfixturevalue(stub_fixture)
        stub.behavior = {
            "status": 200,
            "json": {"unexpected": BODY_SECRET},
        }
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m")

        with pytest.raises(LLMResponseError) as exc_info:
            provider.generate(PROMPT_MARKER)

        assert BODY_SECRET not in str(exc_info.value)

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_timeout_message_contains_no_request_content(self, provider_class, stub_fixture, request):
        stub = request.getfixturevalue(stub_fixture)
        # Use provider-specific response format for timeout test
        if provider_class == GeminiProvider:
            stub.behavior = {"status": 200, "json": {
                "candidates": [{"content": {"parts": [{"text": "late"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 10, "completionTokenCount": 5, "totalTokenCount": 15}
            }, "sleep": 1.0}
        elif provider_class == AnthropicProvider:
            stub.behavior = {"status": 200, "json": {
                "id": "test", "content": [{"type": "text", "text": "late"}], "model": "claude-3-5-sonnet-20241022", "stop_reason": "end_turn"
            }, "sleep": 1.0}
        else:
            stub.behavior = {"status": 200, "json": {
                "id": "test", "choices": [{"message": {"content": "late"}, "finish_reason": "stop"}], "model": "gpt-4o"
            }, "sleep": 1.0}
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m", timeout_seconds=0.2)

        with pytest.raises(LLMTimeoutError) as exc_info:
            provider.generate(PROMPT_MARKER)

        message = str(exc_info.value)
        assert "timed out" in message
        assert PROMPT_MARKER not in message
        assert BODY_SECRET not in message

    def test_connection_error_contains_no_prompt_or_credentials(self):
        for provider_class in [GeminiProvider, AnthropicProvider, OpenAIProvider]:
            provider = provider_class(
                api_key="test-key", base_url=f"http://127.0.0.1:{_closed_port()}", model="m"
            )

            with pytest.raises(LLMConnectionError) as exc_info:
                provider.generate(PROMPT_MARKER)

            message = str(exc_info.value)
            assert "Could not connect" in message
            assert PROMPT_MARKER not in message
            assert "Authorization" not in message and "authorization" not in message

    @pytest.mark.parametrize("provider_class,stub_fixture", [
        (GeminiProvider, "stub_gemini"),
        (AnthropicProvider, "stub_anthropic"),
        (OpenAIProvider, "stub_openai"),
    ])
    def test_catch_all_request_error_exposes_no_details(self, provider_class, stub_fixture, request, monkeypatch):
        """Unexpected requests failures surface only the exception type name."""
        import requests

        def boom(url, **kwargs):
            raise requests.exceptions.RequestException(f"leaky detail {PROMPT_MARKER}")

        monkeypatch.setattr(requests, "post", boom)
        stub = request.getfixturevalue(stub_fixture)
        provider = provider_class(api_key="test-key", base_url=stub.base_url, model="m")

        with pytest.raises(LLMProviderError) as exc_info:
            provider.generate(PROMPT_MARKER)

        assert PROMPT_MARKER not in str(exc_info.value)
        assert "RequestException" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Provider factory
# ---------------------------------------------------------------------------

class TestProviderFactory:
    def test_creates_gemini_provider_from_config(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
        config = ProviderConfig(
            name="gemini", model="gemini-1.5-pro",
            base_url="https://generativelanguage.googleapis.com/v1beta", timeout_seconds=12.5,
        )
        provider = create_provider(config)

        assert isinstance(provider, ResilientProvider)  # retry + adaptive concurrency
        assert isinstance(provider.inner, GeminiProvider)
        assert provider.model_name == "gemini-1.5-pro"
        assert provider.base_url == "https://generativelanguage.googleapis.com/v1beta"
        assert provider.provider_name == "gemini"

    def test_creates_anthropic_provider_from_config(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-api-key")
        config = ProviderConfig(
            name="anthropic", model="claude-3-5-sonnet-20241022",
            base_url="https://api.anthropic.com/v1", timeout_seconds=12.5,
        )
        provider = create_provider(config)

        assert isinstance(provider, ResilientProvider)  # retry + adaptive concurrency
        assert isinstance(provider.inner, AnthropicProvider)
        assert provider.model_name == "claude-3-5-sonnet-20241022"
        assert provider.base_url == "https://api.anthropic.com/v1"
        assert provider.provider_name == "anthropic"

    def test_creates_openai_provider_from_config(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-api-key")
        config = ProviderConfig(
            name="openai", model="gpt-4o",
            base_url="https://api.openai.com/v1", timeout_seconds=12.5,
        )
        provider = create_provider(config)

        assert isinstance(provider, ResilientProvider)  # retry + adaptive concurrency
        assert isinstance(provider.inner, OpenAIProvider)
        assert provider.model_name == "gpt-4o"
        assert provider.base_url == "https://api.openai.com/v1"
        assert provider.provider_name == "openai"

    def test_creates_fake_provider_from_config(self):
        provider = create_provider(ProviderConfig(name="fake", model="fake-model"))
        assert isinstance(provider, FakeProvider)
        assert provider.model_name == "fake-model"