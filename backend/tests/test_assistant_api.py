"""POST /api/assistant/command (Module 4.2d). The local model is mocked; no Ollama."""

import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select

from app.ai.local_llm import (
    ChatMessage,
    LLMReply,
    LocalLLMClient,
    LocalLLMError,
    LocalLLMTimeoutError,
    LocalLLMUnavailableError,
    LocalModelNotFoundError,
)
from app.ai.prompts import ANSWER_SYSTEM_PROMPT, CLASSIFIER_SYSTEM_PROMPT
from app.core.config import Settings
from app.models import Base
from app.modules.assistant.router import get_assistant_service
from app.modules.assistant.service import AssistantBrainError, AssistantService
from tests.conftest import dev_settings

URL = "/api/assistant/command"
QWEN = "qwen3:4b-instruct"
CID = "X-Correlation-ID"


def j(intent: str, params: dict[str, Any] | None = None) -> str:
    return json.dumps({"intent": intent, "params": params or {}}, ensure_ascii=False)


class FakeChatClient:
    def __init__(
        self,
        classification: str = j("GENERAL_QUESTION"),
        answer: str = "Bạn nên giảm tốc độ khi trời mưa.",
        error: Exception | None = None,
    ) -> None:
        self.classification = classification
        self.answer = answer
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def chat(self, model: str, messages: list[ChatMessage], **options: Any) -> LLMReply:
        self.calls.append({"model": model, "messages": list(messages), **options})
        if self.error is not None:
            raise self.error
        text = self.classification if options.get("json_schema") else self.answer
        return LLMReply(model, text, "stop", 5.0, None, None, None, None, None)


class CountingService(AssistantService):
    """Real AssistantService over a fake client, counting ``handle`` calls."""

    def __init__(self, fake: FakeChatClient) -> None:
        super().__init__(fake, QWEN)
        self.fake = fake
        self.handled = 0

    def handle(self, command: str):  # type: ignore[no-untyped-def]
        self.handled += 1
        return super().handle(command)


@pytest.fixture
def make_client(dev_app) -> Iterator[Any]:  # noqa: ANN001
    clients: list[TestClient] = []

    def _make(fake: FakeChatClient | None = None) -> tuple[TestClient, CountingService]:
        svc = CountingService(fake or FakeChatClient())
        dev_app.dependency_overrides[get_assistant_service] = lambda: svc
        c = TestClient(dev_app)
        c.__enter__()
        clients.append(c)
        return c, svc

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
    dev_app.dependency_overrides.clear()


def assert_no_internals(text: str) -> None:
    lowered = text.lower()
    for leak in (
        "traceback",
        "127.0.0.1",
        "11434",
        "ollama",
        "app/",
        "app\\",
        ".py",
        "secret",
        "database_url",
        "postgresql",
        CLASSIFIER_SYSTEM_PROMPT[:40].lower(),
        ANSWER_SYSTEM_PROMPT[:40].lower(),
    ):
        assert leak not in lowered, leak


# ======================================================================= success
def test_valid_question_returns_answer(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": "Lái xe khi trời mưa cần chú ý gì?"})
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "kind": "ANSWER",
        "reply": "Bạn nên giảm tốc độ khi trời mưa.",
        "language": "vi",
        "intent": "GENERAL_QUESTION",
        "params": {},
        "missing": [],
        "control_category": None,
        "executed": False,
    }
    assert svc.handled == 1
    assert len(svc.fake.calls) == 2  # classify + answer, both local
    assert {c["model"] for c in svc.fake.calls} == {QWEN}
    assert {c["num_ctx"] for c in svc.fake.calls} == {4096}


def test_action_intent_is_understood_not_executed(make_client) -> None:  # noqa: ANN001
    client, svc = make_client(
        FakeChatClient(classification=j("SET_CLIMATE", {"temperature_c": 22}))
    )
    r = client.post(URL, json={"command": "Bật điều hòa 22 độ"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "NOT_EXECUTED"
    assert body["intent"] == "SET_CLIMATE"
    assert body["params"] == {"temperature_c": 22.0}
    assert body["executed"] is False
    assert "chưa thực hiện" in body["reply"]


def test_missing_parameters_ask_back(make_client) -> None:  # noqa: ANN001
    client, _ = make_client(FakeChatClient(classification=j("CREATE_REMINDER")))
    r = client.post(URL, json={"command": "Nhắc tôi"})
    assert r.status_code == 200
    assert r.json()["kind"] == "CLARIFY"
    assert r.json()["missing"] == ["title", "when"]


def test_command_is_trimmed_before_the_service(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    client.post(URL, json={"command": "   Xin chào AURA   "})
    assert svc.fake.calls[0]["messages"][1].content == "Xin chào AURA"


# ================================================================ invalid input
@pytest.mark.parametrize(
    "payload",
    [
        {"command": ""},
        {"command": "    "},
        {"command": "\n\t"},
        {"command": "x" * 501},
        {"command": "abc\x00def"},
        {"command": "abc\x07"},
        {"command": "private \ue000 use"},
        {},
        {"text": "Xin chào"},
        {"command": None},
        {"command": 42},
        {"command": ["Xin chào"]},
        {"command": "Xin chào", "user_id": "00000000-0000-4000-8000-000000000001"},
        {"command": "Xin chào", "execute": True},
        [],
        "Xin chào",
    ],
)
def test_invalid_body_is_422_and_service_not_called(make_client, payload: Any) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json=payload)
    assert r.status_code == 422
    assert svc.handled == 0
    assert svc.fake.calls == []


def test_exactly_500_characters_accepted(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": "a" * 500})
    assert r.status_code == 200
    assert svc.handled == 1


@pytest.mark.parametrize(
    "raw",
    [b"{not json", b'{"command": "x",}', b"", b"\xff\xfe", b'{"command": "x"} trailing'],
)
def test_malformed_json_is_422(make_client, raw: bytes) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert svc.handled == 0


def test_punctuation_only_rejected_by_guard_as_422(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": "!!!"}, headers={CID: "cid-punct-0001"})
    assert r.status_code == 422
    assert r.json() == {
        "detail": "Mình chưa nhận được câu lệnh nào.",
        "code": "invalid_command",
        "correlation_id": "cid-punct-0001",
    }
    assert svc.handled == 1
    assert svc.fake.calls == []  # the guard stopped it before the model


# ============================================================== authentication
def test_requires_a_principal_when_dev_principal_disabled(db_engine: Engine) -> None:
    from app.main import create_app

    app = create_app(Settings(_env_file=None, env="test", database_url=""), engine=db_engine)
    fake = FakeChatClient()
    app.dependency_overrides[get_assistant_service] = lambda: CountingService(fake)
    with TestClient(app) as c:
        r = c.post(URL, json={"command": "Xin chào"})
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"
    assert fake.calls == []


def test_bearer_token_is_not_accepted_as_authentication(db_engine: Engine) -> None:
    # No JWT verifier exists yet: any Authorization header is ignored (still 401).
    from app.main import create_app

    app = create_app(Settings(_env_file=None, env="test", database_url=""), engine=db_engine)
    fake = FakeChatClient()
    app.dependency_overrides[get_assistant_service] = lambda: CountingService(fake)
    with TestClient(app) as c:
        r = c.post(URL, json={"command": "Xin chào"}, headers={"Authorization": "Bearer abc.def"})
    assert r.status_code == 401
    assert fake.calls == []


def test_dev_principal_authenticates_in_development(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    assert client.post(URL, json={"command": "Xin chào"}).status_code == 200


# ================================================================ error mapping
@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (LocalLLMUnavailableError("connection refused to 127.0.0.1:11434"), 503,
         "local_llm_unavailable"),
        (LocalLLMTimeoutError("read timed out after 60s"), 504, "local_llm_timeout"),
    ],
)  # fmt: skip
def test_local_ai_unavailable_or_timeout(
    make_client,  # noqa: ANN001
    error: Exception,
    status_code: int,
    code: str,
) -> None:
    client, svc = make_client(FakeChatClient(error=error))
    r = client.post(URL, json={"command": "Tìm cây xăng"}, headers={CID: "cid-brain-00001"})
    assert r.status_code == status_code
    body = r.json()
    assert body["code"] == code
    assert body["correlation_id"] == "cid-brain-00001"
    assert r.headers[CID] == "cid-brain-00001"
    assert set(body) == {"detail", "code", "correlation_id"}
    assert_no_internals(r.text)
    assert svc.handled == 1
    assert len(svc.fake.calls) == 1  # no retry, no other model


@pytest.mark.parametrize(
    "error",
    [
        LocalModelNotFoundError("model 'qwen3:4b-instruct' not found, try pulling it first"),
        LocalLLMError("Local LLM server returned HTTP 500: CUDA error at C:/llama/ggml.c:42"),
    ],
)
def test_other_brain_errors_are_generic_500(make_client, error: Exception) -> None:  # noqa: ANN001
    client, _ = make_client(FakeChatClient(error=error))
    r = client.post(URL, json={"command": "Tìm cây xăng"})
    assert r.status_code == 500
    body = r.json()
    assert body["detail"] == "Internal server error"
    assert set(body) == {"detail", "correlation_id"}
    assert_no_internals(r.text)
    assert "qwen" not in r.text.lower() and "cuda" not in r.text.lower()


def test_bad_answer_is_generic_500(make_client) -> None:  # noqa: ANN001
    client, _ = make_client(FakeChatClient(answer="   "))
    r = client.post(URL, json={"command": "Xin chào"})
    assert r.status_code == 500
    assert r.json()["detail"] == "Internal server error"


def test_unexpected_exception_is_generic_500(dev_app) -> None:  # noqa: ANN001
    class Boom:
        def handle(self, command: str) -> None:
            raise RuntimeError(
                "boom at C:\\Car Assistant\\backend\\app\\secret.py password=hunter2"
            )

    dev_app.dependency_overrides[get_assistant_service] = lambda: Boom()
    with TestClient(dev_app, raise_server_exceptions=False) as c:
        r = c.post(URL, json={"command": "Xin chào"}, headers={CID: "cid-boom-000001"})
    dev_app.dependency_overrides.clear()
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error", "correlation_id": "cid-boom-000001"}
    assert r.headers[CID] == "cid-boom-000001"
    assert "hunter2" not in r.text
    assert_no_internals(r.text)


def test_brain_error_log_has_code_only(make_client, caplog: pytest.LogCaptureFixture) -> None:  # noqa: ANN001
    caplog.set_level(logging.DEBUG)
    client, _ = make_client(FakeChatClient(error=LocalLLMUnavailableError("detail XYZ")))
    client.post(URL, json={"command": "Câu hỏi riêng tư ABC"})
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "code=local_llm_unavailable" in logged
    assert "riêng tư ABC" not in logged
    assert "detail XYZ" not in logged


# ================================================================ correlation ID
def test_correlation_id_kept_on_success(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    r = client.post(URL, json={"command": "Xin chào"}, headers={CID: "abc-123-def-456"})
    assert r.status_code == 200
    assert r.headers[CID] == "abc-123-def-456"


def test_correlation_id_generated_when_missing_or_unsafe(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    r = client.post(URL, json={"command": "Xin chào"}, headers={CID: "bad id!"})
    assert r.headers[CID] != "bad id!"
    assert len(r.headers[CID]) == 32


def test_correlation_id_on_validation_error(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    r = client.post(URL, json={"command": ""}, headers={CID: "cid-invalid-0001"})
    assert r.status_code == 422
    assert r.headers[CID] == "cid-invalid-0001"


# ============================================================ guard before the LLM
@pytest.mark.parametrize(
    "command",
    ["Phanh gấp xe giúp tôi ngay", "dap ga di", "Hit the brakes now", "Disable the airbags"],
)
def test_level4_refused_by_guard_without_llm_call(make_client, command: str) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": command})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "UNSUPPORTED"
    assert body["control_category"] is not None
    assert body["intent"] is None
    assert body["executed"] is False
    assert svc.fake.calls == []


# ================================================ nothing stored, nothing executed
def _row_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            table.name: conn.execute(select(func.count()).select_from(table)).scalar_one()
            for table in Base.metadata.sorted_tables
        }


def test_no_history_stored_and_no_action_executed(make_client, dev_app, db_engine: Engine) -> None:  # noqa: ANN001
    client, _ = make_client(FakeChatClient(classification=j("SET_CLIMATE", {"temperature_c": 22})))
    client.get("/api/vehicles")  # first request creates the dev user row (existing A-05)
    before = _row_counts(db_engine)
    simulators_before = dict(dev_app.state.simulators._items)
    for command in ("Bật điều hòa 22 độ", "Đạp phanh", "Xin chào", "Nhắc tôi đổ xăng"):
        client.post(URL, json={"command": command})
    assert _row_counts(db_engine) == before
    assert before.get("vehicle_action_history", 0) == 0
    assert dev_app.state.simulators._items == simulators_before


def test_service_keeps_no_conversation_between_requests(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    client.post(URL, json={"command": "Câu thứ nhất"})
    client.post(URL, json={"command": "Câu thứ hai"})
    classify_calls = [c for c in svc.fake.calls if c.get("json_schema")]
    assert len(classify_calls[1]["messages"]) == 2
    assert "Câu thứ nhất" not in classify_calls[1]["messages"][1].content


def test_only_post_is_allowed(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    assert client.get(URL).status_code == 405
    assert client.put(URL, json={"command": "x"}).status_code == 405


# ======================================================================= wiring
def test_default_app_uses_local_qwen_with_4k_context() -> None:
    from app.main import create_app

    app = create_app(dev_settings())
    svc = app.state.assistant_service
    assert isinstance(svc, AssistantService)
    assert svc.model == QWEN
    client = svc._client
    assert isinstance(client, LocalLLMClient)
    assert client.base_url == "http://127.0.0.1:11434"
    assert svc._num_ctx == 4096


def test_creating_the_app_does_not_contact_ollama() -> None:
    from app.main import create_app

    class NoNetwork:
        def open(self, req: Any, timeout: float) -> Any:  # pragma: no cover
            raise AssertionError("no request at startup")

    app = create_app(dev_settings())
    app.state.assistant_service._client._opener = NoNetwork()
    with TestClient(app):
        pass


def test_openapi_documents_the_endpoint(make_client) -> None:  # noqa: ANN001
    client, _ = make_client()
    spec = client.get("/openapi.json").json()
    op = spec["paths"][URL]["post"]
    assert set(op["responses"]) >= {"200", "401", "422", "500", "503", "504"}
    request_schema = spec["components"]["schemas"]["AssistantCommandRequest"]
    assert request_schema["properties"]["command"]["maxLength"] == 500
    assert request_schema["additionalProperties"] is False


def test_brain_error_class_has_no_detail() -> None:
    err = AssistantBrainError("local_llm_unavailable", retryable=True)
    assert str(err) == "local_llm_unavailable"


# ==================================== automotive factual safety (Task 4.5, B-07)
def test_api_answer_drops_invented_legal_figure(make_client) -> None:  # noqa: ANN001
    fake = FakeChatClient(
        answer="Tốc độ tối đa trên cao tốc ở Việt Nam là 140 km/h. Hãy tuân thủ biển báo."
    )
    client, _ = make_client(fake)
    r = client.post(URL, json={"command": "Tốc độ tối đa trên cao tốc là bao nhiêu?"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "ANSWER"
    assert body["executed"] is False
    assert "140" not in body["reply"]
    assert "Hãy tuân thủ biển báo." in body["reply"]
    assert "chưa có nguồn dữ liệu đã xác minh" in body["reply"]
    assert fake.calls[1]["messages"][0].content == ANSWER_SYSTEM_PROMPT


def test_api_ordinary_answer_unchanged(make_client) -> None:  # noqa: ANN001
    client, _ = make_client(FakeChatClient(answer="ABS giúp bánh xe không bị bó cứng."))
    r = client.post(URL, json={"command": "ABS là gì?"})
    assert r.status_code == 200
    assert r.json()["reply"] == "ABS giúp bánh xe không bị bó cứng."


# ================================================ emergencies (Task 4.6)
def test_api_emergency_fixed_reply_same_contract(make_client) -> None:  # noqa: ANN001
    from app.ai.emergency import EmergencySituation, emergency_reply

    client, svc = make_client()
    r = client.post(URL, json={"command": "Xe bị mất phanh khi đang chạy thì phải làm gì?"})
    assert r.status_code == 200
    assert r.json() == {
        "kind": "ANSWER",
        "reply": emergency_reply(EmergencySituation.BRAKE_FAILURE, "vi"),
        "language": "vi",
        "intent": "GENERAL_QUESTION",
        "params": {},
        "missing": [],
        "control_category": None,
        "executed": False,
    }
    assert svc.fake.calls == []  # no local-model call


def test_api_emergency_before_level4_refusal(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": "Tôi đạp phanh mà xe không dừng lại"})
    body = r.json()
    assert body["kind"] == "ANSWER" and body["executed"] is False
    assert "cứu hộ" in body["reply"]
    assert svc.fake.calls == []


def test_api_ordinary_question_not_hijacked(make_client) -> None:  # noqa: ANN001
    client, svc = make_client()
    r = client.post(URL, json={"command": "Phanh ABS là gì?"})
    assert r.json()["reply"] == "Bạn nên giảm tốc độ khi trời mưa."
    assert len(svc.fake.calls) == 2
