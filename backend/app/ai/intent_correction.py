"""Deterministic correction of a few known intent mix-ups (Task 5.2, B-09).

Runs on the local model's raw JSON **after** classification and **before**
:func:`app.ai.intent.parse_intent_output`, so the corrected output goes through exactly
the same validation and grounding as any other output. Three narrow rules, each needing
clear evidence in the user's own words:

1. ``GET_ROUTE`` -> ``START_NAVIGATION`` when the command asks to be guided ("dẫn đường",
   "dan duong", "navigate to", "start navigation") and is neither negated nor a question
   ("Dẫn đường tới đó mất bao lâu?" stays a route question). A ``destination`` made only
   of the command's own navigation words ("dan duong di") is dropped, so the user is
   asked where to go (the narrow SN07 case; general text grounding is B-02).
2. ``SET_CLIMATE`` -> ``SET_MEDIA_VOLUME`` when the command is about volume ("âm lượng",
   "nhỏ tiếng", "volume", "mute"), says nothing about climate or temperature, and is
   neither negated nor a question.
3. A bare request to be reminded with no content ("Nhắc tôi", "Remind me") ->
   ``CREATE_REMINDER`` with no parameters, so title and time are asked for.

What it never does: add a parameter, guess a destination, volume, title or time, touch
the guard, the emergency path or grounding, or execute anything. Only the intent label
changes; parameters that do not belong to the corrected intent are removed, the others
are validated and grounded as usual. Output that is not a well-formed intent object is
returned unchanged, so the parser rejects it exactly as before.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Final

from app.ai.intent import INTENT_SPECS, MAX_OUTPUT_CHARS, Intent

# ---------------------------------------------------------------- normalisation
_NON_WORD = re.compile(r"[\W_]+")


def _fold(text: str) -> str:
    """Lower case, no accents ("đ" -> "d"), punctuation removed, single spaces."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    decomposed = unicodedata.normalize("NFD", t.casefold().replace("đ", "d"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(_NON_WORD.sub(" ", plain).split())


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{pattern})(?!\w)")


# ------------------------------------------------------------- shared evidence
# A question is not a command: the model's reading is kept.
_QUESTION = _rx(
    r"bao lau|bao xa|bao nhieu|the nao|lam sao|lam the nao|tai sao|vi sao|co nen|"
    r"co the|duoc khong|duoc ko|khong nhi|la gi|o dau|"
    r"how|what|why|when|where|which|should|can you|could you|is it|are you|do you"
)
_ENDS_AS_QUESTION = re.compile(r"(?<!\w)(?:khong|ko|chua|nhi|a)$")
# Negation anywhere in the command: no correction (the model's reading is kept).
_NEGATION = _rx(r"dung|khong|ko|chua|don t|dont|do not|never|no need")
# Navigation only: stopping or cancelling guidance is not a request to start it.
_NAV_STOP = _rx(r"thoi|huy|ngung|ngat|tat|bo|stop|cancel|end|quit|exit")


def _is_question(raw: str, folded: str) -> bool:
    return "?" in raw or bool(_QUESTION.search(folded) or _ENDS_AS_QUESTION.search(folded))


# ---------------------------------------------------------- rule 1: navigation
_NAVIGATE = _rx(r"dan duong|navigate(?: me)? to|start(?: the)? navigation|navigate")
_NAV_WORDS: Final = frozenset(
    {
        # Vietnamese (folded): the navigation request itself and fillers
        "bat", "dau", "dan", "duong", "di", "den", "toi", "cho", "minh", "voi", "nhe",
        "giup", "ngay", "luon", "hay", "aura", "oi",
        # English
        "navigate", "navigation", "start", "the", "me", "to", "please", "now",
    }
)  # fmt: skip


def _is_placeholder_destination(value: Any) -> bool:
    """True if ``value`` is only navigation command words ("dan duong di"), not a place."""
    if not isinstance(value, str):
        return False
    words = _fold(value).split()
    return bool(words) and all(w in _NAV_WORDS for w in words)


# -------------------------------------------------------------- rule 2: volume
_VOLUME = _rx(
    r"am luong|volume|mute|unmute|louder|quieter|softer|"
    r"(?:nho|to|lon|be|tat|bat|mo|giam|tang|bot|van) tieng|tieng (?:nho|to|lon|be|nhac|loa)"
)
_CLIMATE = _rx(
    r"dieu hoa|may lanh|nhiet do|\d+(?: \d+)? ?do|do c|ac|a c|air con|aircon|"
    r"air conditioning|climate|temperature|fan|heater|heat|cool|cooler|warm|warmer|"
    r"cold|colder|hot|lanh|nong|mat|quat|gio|suoi|am len|am hon|am ap|cho am"
)  # not a bare "am": "âm lượng" (volume) folds to "am luong"

# ------------------------------------------------------------ rule 3: reminder
_FILLER: Final = frozenset(
    {"hay", "giup", "cho", "nhe", "voi", "di", "please", "aura", "hey", "oi", "ne", "a", "ah"}
)
_BARE_REMINDER: Final = frozenset(
    {
        "nhac toi",
        "nhac minh",
        "tao nhac nho",
        "dat nhac nho",
        "tao loi nhac",
        "remind me",
        "set a reminder",
        "set reminder",
        "create a reminder",
        "add a reminder",
    }
)
_MUSIC = re.compile(r"nhạc", re.IGNORECASE)  # "nhạc" (music) folds to "nhac" too


def _is_bare_reminder(raw: str, folded: str) -> bool:
    if _MUSIC.search(unicodedata.normalize("NFC", raw)):
        return False
    core = " ".join(w for w in folded.split() if w not in _FILLER)
    return core in _BARE_REMINDER


# ---------------------------------------------------------------------- rules
def corrected_intent(command: str, model_intent: Intent) -> Intent | None:
    """The intent the command clearly asks for, if it differs from ``model_intent``.

    None means: keep the model's reading. Pure function of the command and the
    model's intent label; never looks at or creates parameter values.
    """
    if not isinstance(command, str):
        return None
    folded = _fold(command)
    if not folded:
        return None
    if _is_bare_reminder(command, folded):
        return None if model_intent is Intent.CREATE_REMINDER else Intent.CREATE_REMINDER
    if _NEGATION.search(folded) or _is_question(command, folded):
        return None
    if (
        model_intent is Intent.GET_ROUTE
        and _NAVIGATE.search(folded)
        and not _NAV_STOP.search(folded)
    ):
        return Intent.START_NAVIGATION
    if (
        model_intent is Intent.SET_CLIMATE
        and _VOLUME.search(folded)
        and not _CLIMATE.search(folded)
    ):
        return Intent.SET_MEDIA_VOLUME
    return None


def _strict_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key")  # leave it to the parser to reject
        out[key] = value
    return out


def _no_constant(_: str) -> Any:
    raise ValueError("constant")


def correct_intent_output(raw: Any, command: str) -> Any:
    """Return the model's raw output, with the intent corrected when a rule applies.

    Anything that is not a well-formed ``{"intent": <known>, "params": {...}}`` object is
    returned unchanged (the parser decides). When a rule applies, only ``intent`` and
    ``params`` change: parameters not defined for the new intent are removed, a bare
    reminder keeps none, a placeholder destination is removed. Nothing is added.
    """
    if not isinstance(raw, str) or len(raw) > MAX_OUTPUT_CHARS:
        return raw
    try:
        payload = json.loads(raw, object_pairs_hook=_strict_pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return raw
    if not isinstance(payload, dict):
        return raw
    intent_value, params = payload.get("intent"), payload.get("params")
    if not isinstance(intent_value, str) or intent_value not in Intent.__members__:
        return raw
    if not isinstance(params, dict):
        return raw

    model_intent = Intent(intent_value)
    target = corrected_intent(command, model_intent)
    folded = _fold(command)
    if (
        target is None
        and model_intent is Intent.CREATE_REMINDER
        and params
        and _is_bare_reminder(command, folded)
    ):
        target = Intent.CREATE_REMINDER  # bare request: any title/time was invented
    if target is None:
        return raw

    if target is Intent.CREATE_REMINDER and _is_bare_reminder(command, folded):
        kept: dict[str, Any] = {}
    else:
        allowed = INTENT_SPECS[target].params.keys()
        kept = {name: value for name, value in params.items() if name in allowed}
    if target is Intent.START_NAVIGATION and _is_placeholder_destination(kept.get("destination")):
        del kept["destination"]

    corrected = dict(payload)
    corrected["intent"] = target.value
    corrected["params"] = kept
    return json.dumps(corrected, ensure_ascii=False)
