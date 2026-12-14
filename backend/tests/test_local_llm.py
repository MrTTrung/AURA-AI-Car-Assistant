"""Tests for the local-only LLM client (Module 4.1). No real model is needed."""

import io
import json
import logging
import socket
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.ai.local_llm import (
    MAX_CONTEXT_TOKENS,
    ChatMessage,
    LocalLLMClient,
    LocalLLMConfigError,
    LocalLLMError,
    LocalLLMTimeoutError,
    LocalLLMUnavailableError,
    LocalModelNotFoundError,
    validate_base_url,
    validate_model_name,
)

USER = [ChatMessage("user", "Xin chào AURA")]
OK_CHAT = {
    "model": "qwen3:4b",
    "message": {"role": "assistant", "content": " Xin chào! "},
    "done_reason": "stop",
    "load_duration": 2_000_000,
    "prompt_eval_duration": 10_000_000,
    "prompt_eval_count": 12,
    "eval_duration": 500_000_000,
    "eval_count": 20,
}


# ---------------------------------------------------------------- fakes --------
class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FakeOpener:
    def __init__(self, body=None, exc=None):
        self.body = body
        self.exc = exc
        self.requests = []

    def open(self, req, timeout):
        self.requests.append((req, timeout))
        if self.exc is not None:
            raise self.exc
        return _Resp(json.dumps(self.body).encode())

    def sent_payload(self):
        return json.loads(self.requests[-1][0].data)


def _http_error(code, body):
    return urllib.error.HTTPError(
        "http://127.0.0.1:11434/api/chat", code, "err", {}, io.BytesIO(json.dumps(body).encode())
    )


# ---------------------------------------------------------------- loopback guard
@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434", "http://127.0.0.2"],
)
def test_loopback_urls_accepted(url):
    assert validate_base_url(url).startswith("http://")


@pytest.mark.parametrize(
    "url",
    [
        "https://api.openai.com",
        "http://example.com:11434",
        "http://192.168.1.5:11434",
        "http://10.0.0.1:11434",
        "http://0.0.0.0:11434",
        "https://127.0.0.1:11434",
        "http://user:pw@127.0.0.1:11434",
        "http://127.0.0.1:11434/v1",
        "http://127.0.0.1:11434?x=1",
        "http://127.0.0.1.evil.com:11434",
        "ftp://127.0.0.1",
        "http://127.0.0.1:notaport",
    ],
)
def test_non_loopback_or_odd_urls_rejected(url):
    with pytest.raises(LocalLLMConfigError):
        LocalLLMClient(url)


@pytest.mark.parametrize("name", ["qwen3:4b", "gemma3:4b", "library/qwen3:4b-q4_K_M"])
def test_local_model_names_accepted(name):
    assert validate_model_name(name) == name


@pytest.mark.parametrize(
    "name",
    ["gpt-oss:120b-cloud", "qwen3-coder:480b-cloud", "x:cloud", "my-cloud", "", "a b", "x;rm"],
)
def test_cloud_or_invalid_model_names_rejected(name):
    with pytest.raises(LocalLLMConfigError):
        validate_model_name(name)


# ---------------------------------------------------------------- chat payload --
def test_chat_parses_reply_and_metrics():
    opener = FakeOpener(OK_CHAT)
    reply = LocalLLMClient(opener=opener).chat("qwen3:4b", USER)
    assert reply.text == "Xin chào!"
    assert reply.done_reason == "stop"
    assert reply.output_tokens == 20
    assert reply.eval_ms == 500
    assert reply.tokens_per_second == pytest.approx(40)
    assert reply.wall_ms >= 0


def test_chat_payload_is_text_only_with_4k_context():
    opener = FakeOpener(OK_CHAT)
    LocalLLMClient(opener=opener).chat("qwen3:4b", USER)
    req, timeout = opener.requests[-1]
    assert req.full_url == "http://127.0.0.1:11434/api/chat"
    payload = opener.sent_payload()
    assert payload["stream"] is False
    assert payload["options"]["num_ctx"] == MAX_CONTEXT_TOKENS == 4096
    assert "tools" not in payload  # the model can never be offered tools
    assert "think" not in payload and "format" not in payload
    assert timeout == 60.0


def test_chat_optional_think_and_json_schema_are_forwarded():
    opener = FakeOpener(OK_CHAT)
    schema = {"type": "object"}
    LocalLLMClient(opener=opener).chat("qwen3:4b", USER, think=False, json_schema=schema)
    payload = opener.sent_payload()
    assert payload["think"] is False
    assert payload["format"] == schema


@pytest.mark.parametrize("num_ctx", [8192, 100, 0])
def test_context_outside_approved_limit_rejected(num_ctx):
    with pytest.raises(LocalLLMConfigError):
        LocalLLMClient(opener=FakeOpener(OK_CHAT)).chat("qwen3:4b", USER, num_ctx=num_ctx)


def test_invalid_messages_rejected():
    client = LocalLLMClient(opener=FakeOpener(OK_CHAT))
    with pytest.raises(LocalLLMConfigError):
        client.chat("qwen3:4b", [])
    with pytest.raises(LocalLLMConfigError):
        client.chat("qwen3:4b", [ChatMessage("user", "   ")])
    with pytest.raises(LocalLLMConfigError):
        client.chat("qwen3:4b", [ChatMessage("user", "x" * 4001)])


def test_cloud_model_rejected_before_any_request():
    opener = FakeOpener(OK_CHAT)
    with pytest.raises(LocalLLMConfigError):
        LocalLLMClient(opener=opener).chat("gpt-oss:120b-cloud", USER)
    assert opener.requests == []


# ---------------------------------------------------------------- failures ------
def test_model_not_installed_maps_to_not_found():
    opener = FakeOpener(exc=_http_error(404, {"error": "model 'nope:1b' not found"}))
    with pytest.raises(LocalModelNotFoundError):
        LocalLLMClient(opener=opener).chat("nope:1b", USER)


def test_server_error_maps_to_generic_error():
    opener = FakeOpener(exc=_http_error(500, {"error": "out of memory"}))
    with pytest.raises(LocalLLMError) as info:
        LocalLLMClient(opener=opener).chat("qwen3:4b", USER)
    assert type(info.value) is LocalLLMError
    assert "500" in str(info.value)


def test_timeout_maps_to_timeout_error():
    opener = FakeOpener(exc=urllib.error.URLError(TimeoutError("timed out")))
    with pytest.raises(LocalLLMTimeoutError):
        LocalLLMClient(opener=opener).chat("qwen3:4b", USER)
    opener = FakeOpener(exc=TimeoutError("timed out"))
    with pytest.raises(LocalLLMTimeoutError):
        LocalLLMClient(opener=opener).chat("qwen3:4b", USER)


def test_invalid_json_response_is_an_error():
    class BadOpener(FakeOpener):
        def open(self, req, timeout):
            return _Resp(b"<html>not json</html>")

    with pytest.raises(LocalLLMError):
        LocalLLMClient(opener=BadOpener()).chat("qwen3:4b", USER)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_server_not_running_maps_to_unavailable():
    client = LocalLLMClient(f"http://127.0.0.1:{_free_port()}", timeout_s=15)
    with pytest.raises(LocalLLMUnavailableError) as info:
        client.chat("qwen3:4b", USER)
    assert type(info.value) is LocalLLMUnavailableError
    with pytest.raises(LocalLLMUnavailableError):
        client.version()


# ---------------------------------------------------------------- real loopback server
class _Handler(BaseHTTPRequestHandler):
    redirect_to: str | None = None

    def log_message(self, *args):  # keep test output quiet
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.redirect_to:
            self.send_response(307)
            self.send_header("Location", self.redirect_to)
            self.end_headers()
            return
        body = json.dumps(OK_CHAT).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def local_server():
    handler = type("H", (_Handler,), {})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, handler
    server.shutdown()
    server.server_close()


def test_real_loopback_roundtrip_ignores_proxy_env(local_server, monkeypatch):
    server, _ = local_server
    # A bogus proxy would make the request fail if it were used.
    monkeypatch.setenv("HTTP_PROXY", "http://203.0.113.1:9")
    monkeypatch.setenv("http_proxy", "http://203.0.113.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    client = LocalLLMClient(f"http://127.0.0.1:{server.server_address[1]}", timeout_s=5)
    assert client.chat("qwen3:4b", USER).text == "Xin chào!"


def test_redirect_to_remote_host_is_refused(local_server):
    server, handler = local_server
    handler.redirect_to = "http://203.0.113.1/api/chat"
    client = LocalLLMClient(f"http://127.0.0.1:{server.server_address[1]}", timeout_s=5)
    with pytest.raises(LocalLLMError, match="redirect"):
        client.chat("qwen3:4b", USER)


# ---------------------------------------------------------------- privacy -------
def test_prompt_and_reply_text_are_never_logged(caplog):
    caplog.set_level(logging.DEBUG, logger="app.ai.local_llm")
    secret_prompt = [ChatMessage("user", "Nhà tôi ở số 12 phố Bí Mật")]
    LocalLLMClient(opener=FakeOpener(OK_CHAT)).chat("qwen3:4b", secret_prompt)
    with pytest.raises(LocalModelNotFoundError):
        LocalLLMClient(opener=FakeOpener(exc=_http_error(404, {"error": "model not found"}))).chat(
            "qwen3:4b", secret_prompt
        )
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "qwen3:4b" in logged
    assert "Bí Mật" not in logged
    assert "Xin chào" not in logged
