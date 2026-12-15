"""AssistantService (Module 4.2c): one command in, one reply out. Executes nothing.

Flow for every command:

0. Emergencies (Task 4.6): after the input checks, :func:`app.ai.emergency.detect_emergency`
   runs. A described emergency (brake failure, smoke or fire, carbon monoxide, accident,
   tyre blowout, a bare call for help) gets a fixed, reviewed reply (``ANSWER`` with
   ``GENERAL_QUESTION``); the LLM is not called. This comes before the guard's Level 4
   refusal on purpose: "Tôi đạp phanh mà xe không dừng" needs safety advice, not "I can't
   control the brakes". The reply executes nothing and says AURA cannot control the car.
1. The deterministic guard runs first (:func:`app.ai.understanding.interpret_command`).
   ``UNSUPPORTED`` or ``INVALID_INPUT`` gets a fixed reply; the LLM is not called.
2. The local model (``AURA_LLM_MODEL``, default ``qwen3:4b-instruct``) classifies the
   command into the approved JSON contract, with the 4096-token context.
3. The backend validates that output (:mod:`app.ai.intent`) and works out the missing
   parameters itself. ``origin`` must have been said by the user (never guessed), and
   every number (temperature, volume, step, Task 4.3) and every on/off value (power,
   muted, Task 4.4) must be stated in the command; a value the user did not say is
   removed, so the user is asked instead.
4. Replies:
   * ``GENERAL_QUESTION``: a second local-model call writes a short answer; sentences
     stating unverified legal or specification figures are removed (Task 4.5).
   * missing required parameters: a fixed question asking for them (``CLARIFY``).
   * any other intent: understood but **not executed** (``NOT_EXECUTED``); no vehicle
     or app action is run, and no vehicle data is reported.
   * not understood / rejected output: ``NOT_UNDERSTOOD``.

Local only: the model is called through :class:`LocalLLMClient` (loopback, no proxy,
no redirects, no cloud model). There is no fallback to another model and nothing is
downloaded; a local-model failure raises :class:`AssistantBrainError`. Nothing is stored
and nothing of the conversation is logged.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Literal, Protocol

from app.ai.answer_policy import remove_unverified_figures
from app.ai.emergency import EmergencyMatch, EmergencySituation, detect_emergency, emergency_reply
from app.ai.grounding import ungrounded_params
from app.ai.guard import ControlCategory, GuardReason, GuardVerdict, screen_command
from app.ai.intent import (
    INTENT_OUTPUT_SCHEMA,
    Intent,
    IntentResult,
    IntentStatus,
    without_params,
)
from app.ai.local_llm import (
    MAX_CONTEXT_TOKENS,
    ChatMessage,
    LLMReply,
    LocalLLMClient,
    LocalLLMConfigError,
    LocalLLMError,
    LocalLLMTimeoutError,
    LocalLLMUnavailableError,
    LocalModelNotFoundError,
    validate_model_name,
)
from app.ai.prompts import ANSWER_SYSTEM_PROMPT, CLASSIFIER_SYSTEM_PROMPT
from app.ai.understanding import interpret_command
from app.core.config import ALLOWED_LLM_MODELS, Settings

logger = logging.getLogger(__name__)

Language = Literal["vi", "en"]

CLASSIFY_MAX_TOKENS = 200
ANSWER_MAX_TOKENS = 256
MAX_ANSWER_CHARS = 1200


class ReplyKind(StrEnum):
    ANSWER = "ANSWER"  # GENERAL_QUESTION answered by the local model
    CLARIFY = "CLARIFY"  # required parameters missing: ask the user
    NOT_EXECUTED = "NOT_EXECUTED"  # understood; no action is run in this module
    NOT_UNDERSTOOD = "NOT_UNDERSTOOD"  # UNKNOWN or output rejected by validation
    UNSUPPORTED = "UNSUPPORTED"  # Level 4 control request stopped by the guard
    INVALID_INPUT = "INVALID_INPUT"  # empty, too long or abnormal characters


@dataclass(frozen=True)
class AssistantReply:
    kind: ReplyKind
    text: str
    language: Language
    intent: Intent | None = None
    params: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    missing: tuple[str, ...] = ()
    control_category: ControlCategory | None = None
    emergency: EmergencySituation | None = None  # set for a fixed emergency reply (4.6)
    executed: Literal[False] = False  # this module never executes anything


class AssistantBrainError(Exception):
    """The local model could not be used. ``code`` is stable; no detail is exposed."""

    def __init__(self, code: str, retryable: bool) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class ChatClient(Protocol):
    def chat(
        self,
        model: str,
        messages: Sequence[ChatMessage],
        *,
        num_ctx: int = ...,
        num_predict: int = ...,
        temperature: float = ...,
        seed: int | None = ...,
        think: bool | None = ...,
        json_schema: dict[str, Any] | None = ...,
        keep_alive: str | None = ...,
    ) -> LLMReply: ...


# --------------------------------------------------------------------- language
_VI_LETTERS = re.compile(r"[đăâêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")
_EN_WORDS = frozenset(
    [
        "the",
        "a",
        "an",
        "to",
        "me",
        "my",
        "i",
        "you",
        "your",
        "is",
        "are",
        "what",
        "how",
        "why",
        "when",
        "where",
        "please",
        "can",
        "could",
        "find",
        "set",
        "turn",
        "remind",
        "navigate",
        "route",
        "take",
        "show",
        "tell",
        "volume",
        "temperature",
        "up",
        "down",
    ]
)
_VI_WORDS = frozenset(
    [
        "toi",
        "ban",
        "minh",
        "cho",
        "di",
        "den",
        "nhac",
        "tim",
        "gi",
        "khong",
        "la",
        "co",
        "duong",
        "xe",
        "o",
        "nao",
        "bao",
        "nhieu",
        "hay",
        "giup",
        "mo",
        "bat",
        "tat",
        "dat",
        "len",
        "xuong",
        "luc",
        "gio",
        "mai",
        "nay",
        "chi",
        "duoc",
    ]
)


def detect_language(text: str) -> Language:
    """Vietnamese unless the command is clearly English (default: Vietnamese)."""
    lowered = text.casefold()
    if _VI_LETTERS.search(lowered):
        return "vi"
    words = re.findall(r"[a-z]+", lowered)
    en = sum(w in _EN_WORDS for w in words)
    vi = sum(w in _VI_WORDS for w in words)
    return "en" if en > vi else "vi"


# ---------------------------------------------------------------------- replies
_TEXT: Mapping[str, Mapping[Language, str]] = MappingProxyType(
    {
        "unsupported": {
            "vi": "Mình không thể điều khiển phanh, ga, vô lăng, hộp số, động cơ hay các hệ "
            "thống an toàn của xe. Bạn hãy tự thao tác khi an toàn.",
            "en": "I can't control the brakes, throttle, steering, gears, engine or safety "
            "systems. Please operate them yourself when it is safe.",
        },
        "empty": {
            "vi": "Mình chưa nhận được câu lệnh nào.",
            "en": "I didn't receive a command.",
        },
        "too_long": {
            "vi": "Câu lệnh quá dài. Bạn nói ngắn gọn hơn nhé.",
            "en": "That command is too long. Please keep it shorter.",
        },
        "bad_chars": {
            "vi": "Câu lệnh có ký tự không hợp lệ. Bạn nhập lại nhé.",
            "en": "The command contains invalid characters. Please try again.",
        },
        "not_understood": {
            "vi": "Mình chưa hiểu yêu cầu này. Bạn nói lại rõ hơn được không?",
            "en": "I didn't understand that. Could you say it more clearly?",
        },
        "not_executed": {
            "vi": "Mình hiểu bạn muốn {action}, nhưng chức năng này chưa được kết nối nên "
            "mình chưa thực hiện gì.",
            "en": "I understand you want to {action}, but this feature is not connected yet, "
            "so I have not done anything.",
        },
        "no_vehicle_data": {
            "vi": "Mình hiểu bạn muốn xem trạng thái xe, nhưng mình chưa đọc được dữ liệu xe "
            "nên không thể cho bạn biết.",
            "en": "I understand you want the vehicle status, but I can't read vehicle data "
            "yet, so I can't tell you.",
        },
    }
)

_ACTION: Mapping[Intent, Mapping[Language, str]] = MappingProxyType(
    {
        Intent.SEARCH_PLACE: {"vi": "tìm địa điểm", "en": "find a place"},
        Intent.GET_ROUTE: {"vi": "tìm đường", "en": "get a route"},
        Intent.START_NAVIGATION: {"vi": "bắt đầu dẫn đường", "en": "start navigation"},
        Intent.SET_CLIMATE: {"vi": "điều chỉnh điều hòa", "en": "adjust the climate"},
        Intent.SET_MEDIA_VOLUME: {"vi": "chỉnh âm lượng", "en": "change the volume"},
        Intent.CREATE_REMINDER: {"vi": "tạo nhắc nhở", "en": "create a reminder"},
        Intent.GET_SCHEDULE: {"vi": "xem lịch", "en": "check your schedule"},
        Intent.SAVE_FAVORITE_PLACE: {
            "vi": "lưu địa điểm yêu thích",
            "en": "save a favourite place",
        },
    }
)

_ASK: Mapping[str, Mapping[Language, str]] = MappingProxyType(
    {
        "query": {"vi": "Bạn muốn tìm địa điểm nào?", "en": "What place should I look for?"},
        "destination": {"vi": "Bạn muốn đi đến đâu?", "en": "Where do you want to go?"},
        "title": {"vi": "Bạn muốn mình nhắc việc gì?", "en": "What should I remind you about?"},
        "when": {"vi": "Bạn muốn được nhắc lúc nào?", "en": "When should I remind you?"},
        "place": {"vi": "Bạn muốn lưu địa điểm nào?", "en": "Which place should I save?"},
        "climate_setting": {
            "vi": "Bạn muốn bật, tắt điều hòa hay đặt bao nhiêu độ?",
            "en": "Should I turn the climate on or off, or set a temperature?",
        },
        "volume_setting": {
            "vi": "Bạn muốn đặt âm lượng bao nhiêu, tăng, giảm hay tắt tiếng?",
            "en": "What volume do you want, or should I turn it up, down or mute it?",
        },
    }
)

_INVALID_INPUT_TEXT = {
    GuardReason.EMPTY: "empty",
    GuardReason.TOO_LONG: "too_long",
    GuardReason.INVALID_CHARACTERS: "bad_chars",
}

# ------------------------------------------------------------- origin grounding
_NON_WORD = re.compile(r"[\W_]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(_NON_WORD.sub(" ", plain).split())


def _said_by_user(value: str, command: str) -> bool:
    """True if ``value`` appears in the command (case, accents and punctuation ignored)."""
    needle = _fold(value)
    return bool(needle) and f" {needle} " in f" {_fold(command)} "


# ----------------------------------------------------------------- answer text
def _clean_answer(text: str) -> str:
    """Drop emoji and invisible characters (the answer may be read aloud)."""
    kept = (
        ch
        for ch in text
        if unicodedata.category(ch) not in ("So", "Cf", "Co", "Cs")
        and not (unicodedata.category(ch) == "Cc" and ch not in "\n")
        and ch != "️"
    )
    return " ".join("".join(kept).split())


class AssistantService:
    def __init__(
        self,
        client: ChatClient,
        model: str,
        num_ctx: int = MAX_CONTEXT_TOKENS,
    ) -> None:
        model = validate_model_name(model)
        if model not in ALLOWED_LLM_MODELS:
            raise LocalLLMConfigError("Model is not one of the approved local models.")
        if not 0 < num_ctx <= MAX_CONTEXT_TOKENS:
            raise LocalLLMConfigError(f"num_ctx must not exceed {MAX_CONTEXT_TOKENS}.")
        self._client = client
        self._model = model
        self._num_ctx = num_ctx

    @classmethod
    def from_settings(cls, settings: Settings) -> AssistantService:
        client = LocalLLMClient(base_url=settings.llm_base_url, timeout_s=settings.llm_timeout)
        return cls(client, settings.llm_model, settings.llm_context_tokens)

    @property
    def model(self) -> str:
        return self._model

    # -- LLM calls ------------------------------------------------------------
    def _chat(self, system: str, command: str, **options: Any) -> LLMReply:
        messages = [ChatMessage("system", system), ChatMessage("user", command)]
        try:
            return self._client.chat(
                self._model, messages, num_ctx=self._num_ctx, temperature=0.0, **options
            )
        except LocalModelNotFoundError as exc:
            raise AssistantBrainError(exc.code, retryable=False) from None
        except LocalLLMTimeoutError as exc:
            raise AssistantBrainError(exc.code, retryable=True) from None
        except LocalLLMUnavailableError as exc:
            raise AssistantBrainError(exc.code, retryable=True) from None
        except LocalLLMConfigError as exc:
            raise AssistantBrainError(exc.code, retryable=False) from None
        except LocalLLMError as exc:
            raise AssistantBrainError(exc.code, retryable=False) from None

    def _classify(self, command: str) -> str:
        reply = self._chat(
            CLASSIFIER_SYSTEM_PROMPT,
            command,
            num_predict=CLASSIFY_MAX_TOKENS,
            json_schema=dict(INTENT_OUTPUT_SCHEMA),
        )
        return reply.text

    def _answer(self, command: str, lang: Language) -> str:
        reply = self._chat(ANSWER_SYSTEM_PROMPT, command, num_predict=ANSWER_MAX_TOKENS)
        text = _clean_answer(reply.text)
        if not text or len(text) > MAX_ANSWER_CHARS:
            raise AssistantBrainError("local_llm_bad_answer", retryable=False)
        # B-07: no unverified legal/specification figure is passed on (Task 4.5).
        return remove_unverified_figures(text, command, lang)

    # -- entry point ----------------------------------------------------------
    def handle(self, command: str) -> AssistantReply:
        started = time.perf_counter()
        reply = self._handle(command)
        logger.info(
            "assistant command kind=%s intent=%s emergency=%s ms=%.0f",
            reply.kind.value,
            reply.intent.value if reply.intent else "-",
            reply.emergency.value if reply.emergency else "-",
            (time.perf_counter() - started) * 1000,
        )
        return reply

    def handle_emergency(self, command: str) -> AssistantReply | None:
        """The fixed emergency reply, or None if ``command`` is not a recognised emergency.

        Pure (P2-01): no local-model call, no database, no network, nothing executed. The
        API answers a recognised emergency with this before touching the database, so it
        still works while PostgreSQL is down. Same checks as step 0 of :meth:`handle`.
        """
        started = time.perf_counter()
        reply = self._emergency_for(command)
        if reply is not None:
            logger.info(
                "assistant command kind=%s intent=%s emergency=%s ms=%.0f path=emergency",
                reply.kind.value,
                reply.intent.value if reply.intent else "-",
                reply.emergency.value if reply.emergency else "-",
                (time.perf_counter() - started) * 1000,
            )
        return reply

    @classmethod
    def _emergency_for(cls, command: str) -> AssistantReply | None:
        if not isinstance(command, str):
            return None
        if screen_command(command).verdict is GuardVerdict.INVALID_INPUT:
            return None
        match = detect_emergency(command)
        if match is None:
            return None
        return cls._emergency(match, command, detect_language(command))

    def _handle(self, command: str) -> AssistantReply:
        lang = detect_language(command) if isinstance(command, str) else "vi"
        emergency = self._emergency_for(command)
        if emergency is not None:
            return emergency
        result = interpret_command(command, self._classify)
        guard = result.guard

        if guard.verdict is GuardVerdict.INVALID_INPUT:
            key = _INVALID_INPUT_TEXT[guard.reason]
            return AssistantReply(ReplyKind.INVALID_INPUT, _TEXT[key][lang], lang)
        if guard.verdict is GuardVerdict.UNSUPPORTED:
            return AssistantReply(
                ReplyKind.UNSUPPORTED,
                _TEXT["unsupported"][lang],
                lang,
                control_category=guard.category,
            )

        intent = result.intent
        if intent is None or not self._acceptable(intent, command):
            return AssistantReply(ReplyKind.NOT_UNDERSTOOD, _TEXT["not_understood"][lang], lang)
        # Principle: never use a number or an on/off value the user did not say (B-03). It
        # is removed, so a required setting becomes missing and the user is asked.
        intent = without_params(intent, ungrounded_params(intent.params, command))
        return self._reply_for(intent, command, lang)

    @staticmethod
    def _emergency(match: EmergencyMatch, command: str, lang: Language) -> AssistantReply:
        # Fixed text only: the local model never writes an emergency procedure (Task 4.6).
        if match.english and not _VI_LETTERS.search(command.casefold()):
            lang = "en"  # e.g. "Help, emergency!" has no word detect_language knows
        return AssistantReply(
            ReplyKind.ANSWER,
            emergency_reply(match.situation, lang),
            lang,
            intent=Intent.GENERAL_QUESTION,
            emergency=match.situation,
        )

    @staticmethod
    def _acceptable(intent: IntentResult, command: str) -> bool:
        if intent.status is IntentStatus.INVALID or intent.intent is Intent.UNKNOWN:
            return False
        origin = intent.params.get("origin")
        # Principle: never guess the origin / current position. It must be the user's words.
        return origin is None or _said_by_user(origin, command)

    def _reply_for(self, result: IntentResult, command: str, lang: Language) -> AssistantReply:
        common = {"intent": result.intent, "params": result.params, "missing": result.missing}
        if result.status is IntentStatus.NEEDS_CLARIFICATION:
            text = " ".join(_ASK[name][lang] for name in result.missing)
            return AssistantReply(ReplyKind.CLARIFY, text, lang, **common)
        if result.intent is Intent.GENERAL_QUESTION:
            return AssistantReply(
                ReplyKind.ANSWER, self._answer(command.strip(), lang), lang, **common
            )
        if result.intent is Intent.GET_VEHICLE_STATUS:
            return AssistantReply(
                ReplyKind.NOT_EXECUTED, _TEXT["no_vehicle_data"][lang], lang, **common
            )
        action = _ACTION[result.intent][lang]
        text = _TEXT["not_executed"][lang].format(action=action)
        return AssistantReply(ReplyKind.NOT_EXECUTED, text, lang, **common)
