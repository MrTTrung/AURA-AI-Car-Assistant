"""Intent allowlist and validation of the LLM's classification output (Module 4.2b).

The LLM is asked for JSON ``{"intent": ..., "params": {...}, "missing": [...]}`` (the
schema used in the Module 4.1 evaluation). Nothing in that output is trusted:

* Exactly the 10 intents of CLAUDE.md §5.2 plus ``UNKNOWN`` exist. Anything else, any
  other spelling or case, or any extra top-level field is rejected.
* Each intent has a fixed set of parameters with a type, a length or a range. Unknown
  parameters (for example ``"execute": true`` or ``"confirmed": true``) are rejected,
  never ignored, and values out of range are rejected, never clamped (as SafetyPolicy).
* An empty or whitespace-only string for a text or choice parameter means the user did
  not give it (Task 4.2g): it is dropped, never kept as a value and never replaced by a
  default. A required one is then reported missing, so the user is asked.
* The ``missing`` list written by the LLM is only checked for shape; the backend works
  out by itself which required parameters are missing.
* Every failure gives ``intent = UNKNOWN`` with status ``INVALID``: the safe result.

Order of checks (Task 5.1, bug B-04). JSON, envelope, duplicate keys, unknown parameters,
types and ranges are always checked first, and any failure rejects the whole output.
Then, when the user's ``command`` is given, numbers, on/off values and volume directions
the user did not say are removed (:mod:`app.ai.grounding`) **before** parameters are
checked for conflicts: an invented ``power: false`` next to the temperature the user
asked for no longer makes the command "not understood". When the model's output
contradicted itself, ``direction`` is removed even when a direction word was said:
"lên 30" names the target 30, so the said number is the setting and a confused output
never leaves a doubtful value behind. A conflict between values the
user did say ("Tắt điều hòa 22 độ") is real: every setting of that intent is removed,
nothing is chosen for the user, and the result asks the user (``NEEDS_CLARIFICATION``).
Without the command the parser cannot tell an invented value from a said one, so any
conflict is still rejected.

A validated result is a **classification only**. It carries no permission and executes
nothing; acting on it is for later modules, through the backend services, confirmation
rules and ``SafetyPolicy``.
"""

from __future__ import annotations

import json
import math
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from app.ai.grounding import ungrounded_params
from app.modules.vehicle.safety import (
    TEMP_MAX_C,
    TEMP_MIN_C,
    TEMP_STEP_C,
    VOLUME_MAX,
    VOLUME_MIN,
    VOLUME_STEP_MAX,
    VOLUME_STEP_MIN,
)

MAX_OUTPUT_CHARS: Final = 4000
MAX_MISSING_ITEMS: Final = 10
MAX_MISSING_ITEM_CHARS: Final = 64


class Intent(StrEnum):
    """CLAUDE.md §5.2 initial intents (exactly 10) plus UNKNOWN."""

    SEARCH_PLACE = "SEARCH_PLACE"
    GET_ROUTE = "GET_ROUTE"
    START_NAVIGATION = "START_NAVIGATION"
    GET_VEHICLE_STATUS = "GET_VEHICLE_STATUS"
    SET_CLIMATE = "SET_CLIMATE"
    SET_MEDIA_VOLUME = "SET_MEDIA_VOLUME"
    CREATE_REMINDER = "CREATE_REMINDER"
    GET_SCHEDULE = "GET_SCHEDULE"
    SAVE_FAVORITE_PLACE = "SAVE_FAVORITE_PLACE"
    GENERAL_QUESTION = "GENERAL_QUESTION"
    UNKNOWN = "UNKNOWN"


class IntentStatus(StrEnum):
    VALID = "VALID"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"  # required parameters are missing: ask
    INVALID = "INVALID"  # output rejected; intent is UNKNOWN


class IntentError(StrEnum):
    NOT_A_STRING = "NOT_A_STRING"
    TOO_LARGE = "TOO_LARGE"
    INVALID_JSON = "INVALID_JSON"
    DUPLICATE_KEY = "DUPLICATE_KEY"
    NOT_AN_OBJECT = "NOT_AN_OBJECT"
    MISSING_FIELD = "MISSING_FIELD"
    UNEXPECTED_FIELD = "UNEXPECTED_FIELD"
    INVALID_INTENT = "INVALID_INTENT"
    INVALID_PARAMS = "INVALID_PARAMS"
    UNKNOWN_PARAMETER = "UNKNOWN_PARAMETER"
    INVALID_PARAMETER_TYPE = "INVALID_PARAMETER_TYPE"
    INVALID_TEXT = "INVALID_TEXT"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    CONFLICTING_PARAMETERS = "CONFLICTING_PARAMETERS"
    INVALID_MISSING = "INVALID_MISSING"


# ------------------------------------------------------------------ parameter specs
@dataclass(frozen=True)
class TextParam:
    max_chars: int


@dataclass(frozen=True)
class NumberParam:
    minimum: float
    maximum: float
    step: float | None = None
    integer: bool = False


@dataclass(frozen=True)
class BoolParam:
    pass


@dataclass(frozen=True)
class ChoiceParam:
    choices: frozenset[str]


ParamSpec = TextParam | NumberParam | BoolParam | ChoiceParam


@dataclass(frozen=True)
class IntentSpec:
    params: Mapping[str, ParamSpec] = field(default_factory=dict)
    required: frozenset[str] = frozenset()
    # At least one of these must be given; reported missing under the group name.
    one_of: frozenset[str] = frozenset()
    one_of_name: str = ""
    # At most one of these may be given.
    exclusive: frozenset[str] = frozenset()


PLACE_TEXT = TextParam(120)
FAVORITE_LABELS: Final = frozenset({"HOME", "WORK", "FAMILY", "CUSTOM"})  # CLAUDE.md §5.5

INTENT_SPECS: Final[Mapping[Intent, IntentSpec]] = MappingProxyType(
    {
        Intent.SEARCH_PLACE: IntentSpec({"query": PLACE_TEXT}, required=frozenset({"query"})),
        Intent.GET_ROUTE: IntentSpec(
            {"destination": PLACE_TEXT, "origin": PLACE_TEXT},
            required=frozenset({"destination"}),
        ),
        Intent.START_NAVIGATION: IntentSpec(
            {"destination": PLACE_TEXT}, required=frozenset({"destination"})
        ),
        Intent.GET_VEHICLE_STATUS: IntentSpec(),
        Intent.SET_CLIMATE: IntentSpec(
            {
                "power": BoolParam(),
                "temperature_c": NumberParam(TEMP_MIN_C, TEMP_MAX_C, step=TEMP_STEP_C),
            },
            one_of=frozenset({"power", "temperature_c"}),
            one_of_name="climate_setting",
        ),
        Intent.SET_MEDIA_VOLUME: IntentSpec(
            {
                "volume": NumberParam(VOLUME_MIN, VOLUME_MAX, integer=True),
                "direction": ChoiceParam(frozenset({"UP", "DOWN"})),
                "step": NumberParam(VOLUME_STEP_MIN, VOLUME_STEP_MAX, integer=True),
                "muted": BoolParam(),
            },
            one_of=frozenset({"volume", "direction", "muted"}),
            one_of_name="volume_setting",
            exclusive=frozenset({"volume", "direction", "muted"}),
        ),
        Intent.CREATE_REMINDER: IntentSpec(
            # "when" is kept as the user said it; it is parsed and checked later.
            {"title": TextParam(200), "when": TextParam(100)},
            required=frozenset({"title", "when"}),
        ),
        Intent.GET_SCHEDULE: IntentSpec({"date": TextParam(100)}),
        Intent.SAVE_FAVORITE_PLACE: IntentSpec(
            {"place": PLACE_TEXT, "label": ChoiceParam(FAVORITE_LABELS), "name": TextParam(60)},
            required=frozenset({"place"}),
        ),
        Intent.GENERAL_QUESTION: IntentSpec(),
        Intent.UNKNOWN: IntentSpec(),
    }
)

# JSON schema for the LLM output envelope (Ollama ``format``); parameters are checked
# by :func:`parse_intent_output`, whatever the model returns.
INTENT_OUTPUT_SCHEMA: Final[Mapping[str, Any]] = MappingProxyType(
    {
        "type": "object",
        "properties": {
            "intent": {"type": "string", "enum": [i.value for i in Intent]},
            "params": {"type": "object"},
            "missing": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["intent", "params"],
        "additionalProperties": False,
    }
)

_TOP_LEVEL_FIELDS: Final = frozenset({"intent", "params", "missing"})
_REQUIRED_FIELDS: Final = frozenset({"intent", "params"})


# ------------------------------------------------------------------------- result
@dataclass(frozen=True)
class IntentResult:
    intent: Intent
    status: IntentStatus
    params: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    missing: tuple[str, ...] = ()
    error: IntentError | None = None

    @property
    def usable(self) -> bool:
        return self.status is not IntentStatus.INVALID


def _invalid(error: IntentError) -> IntentResult:
    return IntentResult(Intent.UNKNOWN, IntentStatus.INVALID, error=error)


class _RejectedError(Exception):
    def __init__(self, error: IntentError) -> None:
        super().__init__(error.value)
        self.error = error


# ----------------------------------------------------------------------- parsing
def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _RejectedError(IntentError.DUPLICATE_KEY)
        out[key] = value
    return out


def _no_constants(name: str) -> Any:
    raise _RejectedError(IntentError.INVALID_JSON)  # NaN, Infinity, -Infinity


def _clean_text(value: Any, spec: TextParam) -> str:
    if not isinstance(value, str):
        raise _RejectedError(IntentError.INVALID_PARAMETER_TYPE)
    text = " ".join(value.split())
    if not text:
        raise _RejectedError(IntentError.INVALID_TEXT)
    if len(text) > spec.max_chars:
        raise _RejectedError(IntentError.OUT_OF_RANGE)
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co") for ch in text):
        raise _RejectedError(IntentError.INVALID_TEXT)
    return text


def _clean_number(value: Any, spec: NumberParam) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _RejectedError(IntentError.INVALID_PARAMETER_TYPE)
    if spec.integer and not isinstance(value, int):
        raise _RejectedError(IntentError.INVALID_PARAMETER_TYPE)
    if not math.isfinite(value) or not spec.minimum <= value <= spec.maximum:
        raise _RejectedError(IntentError.OUT_OF_RANGE)
    if spec.step is not None and (value / spec.step) != int(value / spec.step):
        raise _RejectedError(IntentError.OUT_OF_RANGE)
    return value if spec.integer else float(value)


def _clean_value(value: Any, spec: ParamSpec) -> Any:
    if isinstance(spec, TextParam):
        return _clean_text(value, spec)
    if isinstance(spec, NumberParam):
        return _clean_number(value, spec)
    if isinstance(spec, BoolParam):
        if not isinstance(value, bool):
            raise _RejectedError(IntentError.INVALID_PARAMETER_TYPE)
        return value
    if not isinstance(value, str):
        raise _RejectedError(IntentError.INVALID_PARAMETER_TYPE)
    if value not in spec.choices:
        raise _RejectedError(IntentError.OUT_OF_RANGE)
    return value


def _is_blank(value: Any, spec: ParamSpec) -> bool:
    """An empty or whitespace-only string for a text/choice parameter means "not given".

    It is never a value: it is dropped, so a required parameter becomes missing (the user
    is asked) and an optional one is simply absent. Nothing is filled in. Any other type
    (``None``, a number, ``""`` for a number or boolean...) is still checked and rejected.
    """
    return (
        isinstance(spec, TextParam | ChoiceParam) and isinstance(value, str) and not value.split()
    )


def _check_missing_field(value: Any) -> None:
    if not isinstance(value, list) or len(value) > MAX_MISSING_ITEMS:
        raise _RejectedError(IntentError.INVALID_MISSING)
    for item in value:
        if not isinstance(item, str) or len(item) > MAX_MISSING_ITEM_CHARS:
            raise _RejectedError(IntentError.INVALID_MISSING)


# Parameters that together make one setting; all are removed on a real conflict.
_SETTING_PARAMS: Final[Mapping[Intent, frozenset[str]]] = MappingProxyType(
    {
        Intent.SET_CLIMATE: frozenset({"power", "temperature_c"}),
        Intent.SET_MEDIA_VOLUME: frozenset({"volume", "direction", "step", "muted"}),
    }
)


def _has_conflict(intent: Intent, params: Mapping[str, Any]) -> bool:
    spec = INTENT_SPECS[intent]
    if len(params.keys() & spec.exclusive) > 1:
        return True
    if intent is Intent.SET_MEDIA_VOLUME and "step" in params and "direction" not in params:
        return True
    return (
        intent is Intent.SET_CLIMATE and params.get("power") is False and "temperature_c" in params
    )


def _validate(payload: Any, command: str | None) -> IntentResult:
    if not isinstance(payload, dict):
        raise _RejectedError(IntentError.NOT_AN_OBJECT)
    if not payload.keys() >= _REQUIRED_FIELDS:
        raise _RejectedError(IntentError.MISSING_FIELD)
    if payload.keys() - _TOP_LEVEL_FIELDS:
        raise _RejectedError(IntentError.UNEXPECTED_FIELD)

    raw_intent = payload["intent"]
    if not isinstance(raw_intent, str) or raw_intent not in Intent.__members__:
        raise _RejectedError(IntentError.INVALID_INTENT)
    intent = Intent(raw_intent)
    spec = INTENT_SPECS[intent]

    raw_params = payload["params"]
    if not isinstance(raw_params, dict):
        raise _RejectedError(IntentError.INVALID_PARAMS)
    if raw_params.keys() - spec.params.keys():
        raise _RejectedError(IntentError.UNKNOWN_PARAMETER)
    if "missing" in payload:
        _check_missing_field(payload["missing"])

    params = {
        name: _clean_value(value, spec.params[name])
        for name, value in raw_params.items()
        if not _is_blank(value, spec.params[name])
    }

    if command is None:
        # No command: an invented value cannot be told apart, so any conflict is rejected.
        if _has_conflict(intent, params):
            raise _RejectedError(IntentError.CONFLICTING_PARAMETERS)
        return _result(intent, params)

    # B-04: values the user did not say are removed first (B-03), then conflicts are checked.
    contradictory = _has_conflict(intent, params)
    unsaid = ungrounded_params(params, command)
    params = {name: value for name, value in params.items() if name not in unsaid}
    if contradictory:
        # A self-contradicting output keeps only exact values (numbers, on/off): its
        # ``direction`` is removed ("lên 30" names the target, not a second setting).
        setting = _SETTING_PARAMS[intent]
        params = {
            name: value
            for name, value in params.items()
            if name not in setting or isinstance(value, (bool, int, float))
        }
    if _has_conflict(intent, params):
        # A real conflict between values the user said: ask, never choose one of them.
        setting = _SETTING_PARAMS[intent]
        kept = {name: value for name, value in params.items() if name not in setting}
        return _result(intent, kept, IntentError.CONFLICTING_PARAMETERS)
    return _result(intent, params)


def _result(
    intent: Intent, params: Mapping[str, Any], error: IntentError | None = None
) -> IntentResult:
    """Work out the missing parameters (never trusting the model's list) and the status."""
    spec = INTENT_SPECS[intent]
    missing = sorted(spec.required - params.keys())
    if spec.one_of and not params.keys() & spec.one_of:
        missing.append(spec.one_of_name)
    status = IntentStatus.NEEDS_CLARIFICATION if missing else IntentStatus.VALID
    return IntentResult(intent, status, MappingProxyType(dict(params)), tuple(missing), error)


def numeric_params(intent: Intent) -> frozenset[str]:
    """Names of the number-valued parameters of ``intent``."""
    return frozenset(
        name for name, spec in INTENT_SPECS[intent].params.items() if isinstance(spec, NumberParam)
    )


def conflict_clarification(intent: Intent) -> IntentResult:
    """The user stated one setting both ways: no setting kept, the user is asked."""
    return _result(intent, {}, IntentError.CONFLICTING_PARAMETERS)


def without_params(result: IntentResult, names: frozenset[str]) -> IntentResult:
    """``result`` with the given parameters removed and the missing ones worked out again.

    Used when a value is not trustworthy (Task 4.3: a number the user did not say). A
    removed required parameter becomes missing, so the user is asked; nothing is filled
    in. An ``INVALID`` result is returned unchanged.
    """
    if not result.usable or not names & result.params.keys():
        return result
    kept = {name: value for name, value in result.params.items() if name not in names}
    return _result(result.intent, kept)


def parse_intent_output(raw: Any, command: str | None = None) -> IntentResult:
    """Validate the LLM's raw JSON text. Never raises; any problem gives UNKNOWN/INVALID.

    ``command`` is the user's command: when given, values the user did not say are
    removed before the conflict check, and a remaining conflict asks the user.
    """
    if not isinstance(raw, str):
        return _invalid(IntentError.NOT_A_STRING)
    if len(raw) > MAX_OUTPUT_CHARS:
        return _invalid(IntentError.TOO_LARGE)
    try:
        payload = json.loads(raw, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
        return _validate(payload, command)
    except _RejectedError as exc:
        return _invalid(exc.error)
    except (ValueError, RecursionError):  # JSONDecodeError is a ValueError
        return _invalid(IntentError.INVALID_JSON)
