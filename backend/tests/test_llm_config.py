"""AI Brain configuration (Module 4.2a): AURA_LLM_* settings and decision A-21."""

import pytest
from pydantic import ValidationError

from app.ai import local_llm
from app.core.config import (
    ALLOWED_LLM_MODELS,
    LLM_BACKUP_MODEL,
    LLM_CONTEXT_TOKENS,
    LLM_PRIMARY_MODEL,
    Settings,
)


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _clear_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("AURA_LLM_BASE_URL", "AURA_LLM_MODEL", "AURA_LLM_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)


# -- defaults ----------------------------------------------------------------


def test_defaults() -> None:
    s = make()
    assert s.llm_base_url == "http://127.0.0.1:11434"
    assert s.llm_model == "qwen3:4b-instruct"
    assert s.llm_timeout == 60.0
    assert s.llm_context_tokens == 4096


def test_model_decision_constants() -> None:
    assert LLM_PRIMARY_MODEL == "qwen3:4b-instruct"
    assert LLM_BACKUP_MODEL == "gemma3:4b"
    assert ALLOWED_LLM_MODELS == ("qwen3:4b-instruct", "gemma3:4b")


# -- environment -------------------------------------------------------------


def test_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURA_LLM_BASE_URL", "http://localhost:11500")
    monkeypatch.setenv("AURA_LLM_MODEL", "gemma3:4b")
    monkeypatch.setenv("AURA_LLM_TIMEOUT", "45")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.llm_base_url == "http://localhost:11500"
    assert s.llm_model == "gemma3:4b"
    assert s.llm_timeout == 45.0


def test_invalid_environment_refuses_to_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURA_LLM_BASE_URL", "http://example.com:11434")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_reads_dotenv_file(tmp_path) -> None:
    env = tmp_path / ".env"
    env.write_text("AURA_LLM_MODEL=gemma3:4b\nAURA_LLM_TIMEOUT=30\n", encoding="utf-8")
    s = Settings(_env_file=env)  # type: ignore[call-arg]
    assert s.llm_model == "gemma3:4b"
    assert s.llm_timeout == 30.0


# -- base URL ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:11434", "http://127.0.0.1:11434"),
        ("http://127.0.0.1:11434/", "http://127.0.0.1:11434"),
        ("http://localhost:11434", "http://localhost:11434"),
        ("http://[::1]:11434", "http://[::1]:11434"),
        ("http://127.0.0.2:8080", "http://127.0.0.2:8080"),
        ("  http://127.0.0.1:11434  ", "http://127.0.0.1:11434"),
    ],
)
def test_loopback_urls_accepted(url: str, expected: str) -> None:
    assert make(llm_base_url=url).llm_base_url == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com:11434",
        "http://192.168.1.10:11434",
        "http://10.0.0.1:11434",
        "http://0.0.0.0:11434",
        "http://ollama.com",
        "http://127.0.0.1.nip.io:11434",
        "http://localhost.example.com:11434",
    ],
)
def test_external_hosts_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        make(llm_base_url=url)


@pytest.mark.parametrize(
    "url",
    [
        "http://user:pass@127.0.0.1:11434",
        "http://user@127.0.0.1:11434",
    ],
)
def test_credentials_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        make(llm_base_url=url)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434?x=1",
        "http://127.0.0.1:11434#frag",
        "http://127.0.0.1:11434/api",
        "http://127.0.0.1:11434/v1",
        "https://127.0.0.1:11434",
        "ftp://127.0.0.1:11434",
        "127.0.0.1:11434",
        "http://127.0.0.1:notaport",
        "",
    ],
)
def test_query_fragment_path_scheme_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        make(llm_base_url=url)


def test_error_does_not_echo_credentials() -> None:
    with pytest.raises(ValidationError) as info:
        make(llm_base_url="http://alice:s3cret-pw@127.0.0.1:11434")
    assert "s3cret-pw" not in str(info.value)


def test_url_rules_match_local_llm_client() -> None:
    """The settings must never accept a URL that LocalLLMClient refuses (and vice versa)."""
    samples = [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://example.com:11434",
        "http://u:p@127.0.0.1:11434",
        "http://127.0.0.1:11434/api",
        "https://127.0.0.1:11434",
    ]
    for url in samples:
        try:
            local_llm.validate_base_url(url)
            client_ok = True
        except local_llm.LocalLLMConfigError:
            client_ok = False
        try:
            make(llm_base_url=url)
            settings_ok = True
        except ValidationError:
            settings_ok = False
        assert settings_ok == client_ok, url


# -- model -------------------------------------------------------------------


def test_primary_model_accepted() -> None:
    assert make(llm_model="qwen3:4b-instruct").llm_model == "qwen3:4b-instruct"


def test_backup_model_accepted() -> None:
    assert make(llm_model="gemma3:4b").llm_model == "gemma3:4b"


@pytest.mark.parametrize(
    "model",
    [
        "qwen3:4b-instruct-cloud",
        "gemma3:4b-cloud",
        "gpt-oss:120b-cloud",
        "qwen3:cloud",
    ],
)
def test_cloud_models_rejected(model: str) -> None:
    with pytest.raises(ValidationError) as info:
        make(llm_model=model)
    assert "Cloud models are not allowed" in str(info.value)


@pytest.mark.parametrize(
    "model",
    [
        "qwen3:4b",  # the Thinking build, removed in Module 4.1
        "qwen3:8b",
        "llama3.2:3b",
        "gemma3:12b",
        "Qwen3:4b-instruct",
        "qwen3",
        "",
        "qwen3:4b-instruct; rm -rf /",
    ],
)
def test_models_outside_allowlist_rejected(model: str) -> None:
    with pytest.raises(ValidationError):
        make(llm_model=model)


# -- timeout -----------------------------------------------------------------


@pytest.mark.parametrize("value", [1, 1.5, 60, 600])
def test_timeout_in_range_accepted(value: float) -> None:
    assert make(llm_timeout=value).llm_timeout == float(value)


@pytest.mark.parametrize("value", [0, 0.5, -1, 600.1, 3600, float("nan"), float("inf")])
def test_timeout_out_of_range_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        make(llm_timeout=value)


def test_timeout_not_a_number_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURA_LLM_TIMEOUT", "soon")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


# -- context -----------------------------------------------------------------


def test_context_fixed_at_4096() -> None:
    assert LLM_CONTEXT_TOKENS == 4096
    assert LLM_CONTEXT_TOKENS == local_llm.MAX_CONTEXT_TOKENS


def test_context_cannot_be_raised_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AURA_LLM_CONTEXT_TOKENS", "32768")
    monkeypatch.setenv("AURA_LLM_NUM_CTX", "32768")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.llm_context_tokens == 4096


def test_context_cannot_be_raised_by_argument() -> None:
    s = make(llm_context_tokens=32768)
    assert s.llm_context_tokens == 4096


def test_client_refuses_context_above_limit() -> None:
    """Even if a caller bypassed the settings, LocalLLMClient rejects num_ctx > 4096."""
    client = local_llm.LocalLLMClient(opener=_NoNetwork())
    with pytest.raises(local_llm.LocalLLMConfigError):
        client.chat(
            LLM_PRIMARY_MODEL,
            [local_llm.ChatMessage("user", "xin chào")],
            num_ctx=LLM_CONTEXT_TOKENS + 1,
        )


class _NoNetwork:
    def open(self, req, timeout):  # pragma: no cover - must never be reached
        raise AssertionError("no request may be sent")


# -- other settings unchanged --------------------------------------------------


def test_other_defaults_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    # conftest sets AURA_ENV / AURA_DATABASE_URL / AURA_DEV_PRINCIPAL_ENABLED for every test.
    for name in ("AURA_ENV", "AURA_DATABASE_URL", "AURA_DEV_PRINCIPAL_ENABLED", "AURA_LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    s = make()
    assert s.env == "development"
    assert s.log_level == "INFO"
    assert s.default_timezone == "Asia/Ho_Chi_Minh"
    assert s.dev_principal_enabled is False
    assert s.database_url is None
