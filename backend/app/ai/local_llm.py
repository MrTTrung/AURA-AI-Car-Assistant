"""Local-only LLM client for an Ollama server running on this machine.

Module 4.1 (evaluation stage). Guarantees enforced in code, not by convention:

* **Loopback only.** The base URL must be ``http://`` on 127.0.0.0/8, ``::1`` or
  ``localhost``. Any other host is rejected when the client is built, so conversation
  text cannot leave the machine through this client.
* **No proxy, no redirects.** System proxy settings (``HTTP_PROXY`` ...) are ignored and
  HTTP redirects are refused, so a request cannot be bounced to a remote host.
* **No cloud models.** Ollama ``*-cloud`` model tags (remote inference) are refused.
* **Context capped** at :data:`MAX_CONTEXT_TOKENS` (approved limit: 4K).
* **Text only.** No tool definitions are ever sent; the model can only return text.
  Nothing is executed on the backend or on a vehicle.
* **No content logging.** Prompts and replies are never logged; only model name,
  timing and outcome.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_TIMEOUT_S = 60.0
MAX_CONTEXT_TOKENS = 4096
MIN_CONTEXT_TOKENS = 256
MAX_MESSAGE_CHARS = 4000
MAX_MESSAGES = 20
MAX_ERROR_DETAIL_CHARS = 200

_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/]*(:[A-Za-z0-9._\-]+)?$")

Role = Literal["system", "user", "assistant"]


class LocalLLMError(Exception):
    """Base error. ``code`` is a stable machine-readable identifier."""

    code = "local_llm_error"


class LocalLLMConfigError(LocalLLMError):
    code = "local_llm_config_invalid"


class LocalLLMUnavailableError(LocalLLMError):
    """The local server is not running / not reachable."""

    code = "local_llm_unavailable"


class LocalLLMTimeoutError(LocalLLMUnavailableError):
    code = "local_llm_timeout"


class LocalModelNotFoundError(LocalLLMError):
    """The requested model is not installed in the local server."""

    code = "local_model_not_found"


def _is_loopback_host(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_base_url(url: str) -> str:
    """Return the normalised base URL, or raise if it is not a plain loopback HTTP URL."""
    try:
        parts = urlsplit(url.strip())
        _ = parts.port  # raises ValueError on a malformed port
    except ValueError as exc:
        raise LocalLLMConfigError("Local LLM URL is malformed.") from exc
    if parts.scheme != "http":
        raise LocalLLMConfigError("Local LLM URL must use http:// on this machine.")
    if not _is_loopback_host(parts.hostname or ""):
        raise LocalLLMConfigError("Local LLM URL must point to this machine (loopback only).")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise LocalLLMConfigError("Local LLM URL must not contain credentials, query or fragment.")
    if parts.path not in ("", "/"):
        raise LocalLLMConfigError("Local LLM URL must not contain a path.")
    return f"http://{parts.netloc}"


def validate_model_name(name: str) -> str:
    model = name.strip()
    if not model or len(model) > 100 or not _MODEL_NAME_RE.match(model):
        raise LocalLLMConfigError("Model name is invalid.")
    lowered = model.lower()
    tag = lowered.rsplit(":", 1)[1] if ":" in lowered else ""
    if lowered.endswith("-cloud") or "cloud" in tag:
        raise LocalLLMConfigError("Cloud models are not allowed; only local models.")
    return model


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class LLMReply:
    model: str
    text: str
    done_reason: str | None
    wall_ms: float
    load_ms: float | None
    prompt_eval_ms: float | None
    eval_ms: float | None
    prompt_tokens: int | None
    output_tokens: int | None

    @property
    def tokens_per_second(self) -> float | None:
        if not self.output_tokens or not self.eval_ms:
            return None
        return self.output_tokens / (self.eval_ms / 1000)


class _Opener(Protocol):
    def open(self, req: urllib.request.Request, timeout: float) -> Any: ...


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise LocalLLMError("Local LLM server attempted a redirect; refused.")


def build_local_opener() -> urllib.request.OpenerDirector:
    """Opener with proxies disabled and redirects refused."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _RefuseRedirects())


def _ns_to_ms(value: Any) -> float | None:
    return value / 1_000_000 if isinstance(value, int | float) else None


def _validate_messages(messages: Sequence[ChatMessage]) -> list[dict[str, str]]:
    if not messages or len(messages) > MAX_MESSAGES:
        raise LocalLLMConfigError(f"Between 1 and {MAX_MESSAGES} messages are required.")
    out: list[dict[str, str]] = []
    for m in messages:
        if m.role not in ("system", "user", "assistant"):
            raise LocalLLMConfigError("Invalid message role.")
        if not m.content.strip() or len(m.content) > MAX_MESSAGE_CHARS:
            raise LocalLLMConfigError(f"Message content must be 1..{MAX_MESSAGE_CHARS} characters.")
        out.append({"role": m.role, "content": m.content})
    return out


class LocalLLMClient:
    """Minimal synchronous client for Ollama's native HTTP API on loopback."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        opener: _Opener | None = None,
    ) -> None:
        if not 0 < timeout_s <= 600:
            raise LocalLLMConfigError("timeout_s must be in (0, 600].")
        self.base_url = validate_base_url(base_url)
        self.timeout_s = timeout_s
        self._opener: _Opener = opener or build_local_opener()

    # -- transport ---------------------------------------------------------
    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(  # noqa: S310 - URL is validated loopback http
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._opener.open(req, timeout=self.timeout_s) as resp:
                body = resp.read()
        except urllib.error.HTTPError as exc:
            detail = self._error_detail(exc)
            if exc.code == 404 and "not found" in detail.lower():
                raise LocalModelNotFoundError("The model is not installed locally.") from exc
            raise LocalLLMError(f"Local LLM server returned HTTP {exc.code}: {detail}") from exc
        except LocalLLMError:
            raise
        except TimeoutError as exc:
            raise LocalLLMTimeoutError("Local LLM server did not answer in time.") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise LocalLLMTimeoutError("Local LLM server did not answer in time.") from exc
            raise LocalLLMUnavailableError("Local LLM server is not running.") from exc
        except (ConnectionError, OSError) as exc:
            raise LocalLLMUnavailableError("Local LLM server is not running.") from exc
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LocalLLMError("Local LLM server returned an invalid response.") from exc

    @staticmethod
    def _error_detail(exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            detail = str(json.loads(raw).get("error", raw))
        except Exception:  # best-effort detail only
            detail = exc.reason if isinstance(exc.reason, str) else ""
        return detail[:MAX_ERROR_DETAIL_CHARS]

    # -- API ---------------------------------------------------------------
    def version(self) -> str:
        return str(self._request("GET", "/api/version").get("version", ""))

    def list_models(self) -> list[str]:
        return [m["name"] for m in self._request("GET", "/api/tags").get("models", [])]

    def loaded_models(self) -> list[dict[str, Any]]:
        """Models currently in memory with ``size`` / ``size_vram`` in bytes."""
        return list(self._request("GET", "/api/ps").get("models", []))

    def unload(self, model: str) -> None:
        self._request(
            "POST", "/api/generate", {"model": validate_model_name(model), "keep_alive": 0}
        )

    def chat(
        self,
        model: str,
        messages: Sequence[ChatMessage],
        *,
        num_ctx: int = MAX_CONTEXT_TOKENS,
        num_predict: int = 256,
        temperature: float = 0.0,
        seed: int | None = 42,
        think: bool | None = None,
        json_schema: dict[str, Any] | None = None,
        keep_alive: str | None = None,
    ) -> LLMReply:
        model = validate_model_name(model)
        if not MIN_CONTEXT_TOKENS <= num_ctx <= MAX_CONTEXT_TOKENS:
            raise LocalLLMConfigError(
                f"num_ctx must be within {MIN_CONTEXT_TOKENS}..{MAX_CONTEXT_TOKENS}."
            )
        if not 1 <= num_predict <= 1024:
            raise LocalLLMConfigError("num_predict must be within 1..1024.")
        options: dict[str, Any] = {
            "num_ctx": num_ctx,
            "num_predict": num_predict,
            "temperature": temperature,
        }
        if seed is not None:
            options["seed"] = seed
        payload: dict[str, Any] = {
            "model": model,
            "messages": _validate_messages(messages),
            "stream": False,
            "options": options,
        }
        if think is not None:
            payload["think"] = think
        if json_schema is not None:
            payload["format"] = json_schema
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive

        started = time.perf_counter()
        try:
            data = self._request("POST", "/api/chat", payload)
        except LocalLLMError as exc:
            logger.warning("local_llm chat failed model=%s code=%s", model, exc.code)
            raise
        wall_ms = (time.perf_counter() - started) * 1000
        message = data.get("message") or {}
        reply = LLMReply(
            model=model,
            text=str(message.get("content", "")).strip(),
            done_reason=data.get("done_reason"),
            wall_ms=wall_ms,
            load_ms=_ns_to_ms(data.get("load_duration")),
            prompt_eval_ms=_ns_to_ms(data.get("prompt_eval_duration")),
            eval_ms=_ns_to_ms(data.get("eval_duration")),
            prompt_tokens=data.get("prompt_eval_count"),
            output_tokens=data.get("eval_count"),
        )
        logger.info(
            "local_llm chat ok model=%s wall_ms=%.0f out_tokens=%s",
            model,
            wall_ms,
            reply.output_tokens,
        )
        return reply
