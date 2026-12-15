"""Numeric grounding of the model's parameters (Task 4.3, bug B-03).

The local model sometimes writes numbers the user never said ("Nóng quá" ->
``temperature_c: 25``; "giảm âm lượng" -> ``step: 1``). Range checks cannot catch that:
the invented value is in range. So, after :mod:`app.ai.intent` has validated types,
ranges and conflicts, every number-valued parameter must also be **grounded**: the same
value must be written in the user's command, as digits, in a place that fits it.

* Numbers are read from the command as digits: ``22``, ``20.5``, ``22,5``, ``-5``. Words
  ("hai mươi", "một chút") are not numbers here: "một chút" means "a little", not 1.
* The value must be equal, never rounded or converted (40 said, 30 returned: not
  grounded).
* Each number gets a kind from where it is written, so two settings in one command are
  not mixed up ("Nhiệt độ 22 độ, âm lượng 50"):

  - a unit right after the number decides: ``độ``/``°``/``C``/``degrees`` -> temperature;
    ``nấc``/``%`` -> volume; time, date or distance units (``giờ``, ``phút``, ``km``...)
    -> neither;
  - otherwise the clause decides (clauses are split at ``,`` ``;`` and at "và", "and",
    "rồi", "then"): temperature words only -> temperature; volume words only ->
    volume; both or neither -> either kind.

A number that is not grounded is removed (:func:`app.ai.intent.without_params`): a
required one becomes missing and the user is asked. Nothing is filled in.

The same holds for on/off values (Task 4.4) and the volume ``direction`` (Task 5.1.1),
each read from the command's words; :func:`stated_conflicts` finds an on/off setting
the command states both ways, so the user is asked whatever the model returned.

Place parameters (``query``, ``destination``, ``origin``, ``place``) whose whole value is
only a generic or pointing word ("địa điểm", "nơi", "đó", "here") are removed too (Task
5.3, B-02): such a word names no place, so the user is asked. Other text is not checked.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from typing import Any, Final, Literal

Kind = Literal["temperature", "volume"]

# Kind of each number-valued parameter of app.ai.intent.INTENT_SPECS.
NUMERIC_PARAM_KIND: Final[Mapping[str, Kind]] = {
    "temperature_c": "temperature",
    "volume": "volume",
    "step": "volume",
}

_NUMBER = re.compile(r"(?<![\w.,])(-?\d+(?:[.,]\d+)?)(?![.,]?\d)")
_CLAUSE_SPLIT = re.compile(r"[,;]\s|[,;]$|\b(?:va|and|roi|then)\b")
_TEMPERATURE_UNIT = re.compile(r"\s*(?:°\s*c?|do\b|c\b|degrees?\b|deg\b)")
_VOLUME_UNIT = re.compile(r"\s*(?:%|nac\b|percent\b)")
_OTHER_UNIT = re.compile(
    r"\s*(?:gio\b|h\b|phut\b|p\b|giay\b|s\b|ngay\b|thang\b|nam\b|tuan\b|km\b|m\b|"
    r"hours?\b|minutes?\b|mins?\b|seconds?\b|days?\b|weeks?\b|am\b|pm\b|miles?\b)"
)
_TEMPERATURE_WORDS = re.compile(
    r"\b(?:nhiet do|dieu hoa|may lanh|lanh|nong|temperature|temp|ac|air conditioning|"
    r"climate|degrees?)\b"
)
_VOLUME_WORDS = re.compile(r"\b(?:am luong|tieng|loa|nhac|volume|sound|louder|quieter)\b")


def _plain(text: str) -> str:
    """Casefold, đ -> d and drop accents; punctuation and digits are kept."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _clause_kinds(clause: str) -> frozenset[Kind]:
    temperature = bool(_TEMPERATURE_WORDS.search(clause))
    volume = bool(_VOLUME_WORDS.search(clause))
    if temperature and not volume:
        return frozenset({"temperature"})
    if volume and not temperature:
        return frozenset({"volume"})
    return frozenset({"temperature", "volume"})


def numbers_in_command(command: str) -> list[tuple[float, frozenset[Kind]]]:
    """Every number written in ``command`` with the kinds of setting it may be for."""
    found: list[tuple[float, frozenset[Kind]]] = []
    for clause in _CLAUSE_SPLIT.split(_plain(command)):
        if not clause:
            continue
        clause_kinds = _clause_kinds(clause)
        for match in _NUMBER.finditer(clause):
            rest = clause[match.end() :]
            if _TEMPERATURE_UNIT.match(rest):
                kinds: frozenset[Kind] = frozenset({"temperature"})
            elif _VOLUME_UNIT.match(rest):
                kinds = frozenset({"volume"})
            elif _OTHER_UNIT.match(rest):
                kinds = frozenset()
            else:
                kinds = clause_kinds
            found.append((float(match.group(1).replace(",", ".")), kinds))
    return found


def ungrounded_numbers(params: Mapping[str, Any], command: str) -> frozenset[str]:
    """Names of number-valued parameters whose value is not written in ``command``.

    Booleans are not numbers here. A parameter with no known kind is never trusted.
    """
    written = numbers_in_command(command)
    bad: set[str] = set()
    for name, value in params.items():
        if isinstance(value, bool) or not isinstance(value, int | float):
            continue
        kind = NUMERIC_PARAM_KIND.get(name)
        if kind is None or not any(number == value and kind in kinds for number, kinds in written):
            bad.add(name)
    return frozenset(bad)


# ---------------------------------------------------------------- booleans (Task 4.4)
# Boolean parameters of app.ai.intent.INTENT_SPECS. A boolean is kept only when the
# command states it: an on/off verb about the right device, not negated. "Nóng quá"
# states no power, "Chỉnh âm lượng" states no mute. Negation is checked on the two words
# before the verb: "đừng/không/chưa/don't/not" cancel it (nothing is stated); "bỏ/hủy"
# before "tắt tiếng" means unmute. A command stating both values is ambiguous: neither.
BOOLEAN_PARAMS: Final = frozenset({"power", "muted"})

_WORD = re.compile(r"[^\W_]+")
_ON_VERBS: Final = frozenset({"bat", "mo"})
_OFF_VERBS: Final = frozenset({"tat"})
_CANCEL: Final = frozenset({"dung", "khong", "chua", "dont", "don", "not", "never"})
_UNDO: Final = frozenset({"bo", "huy"})
_SOUND: Final = ("tieng", "am thanh", "loa", "sound", "audio")
_VOLUME_ONLY = re.compile(r"\b(?:am luong|tieng|loa|nhac|volume|sound|audio|radio)\b")


def _starts_with_any(words: list[str], start: int, phrases: tuple[str, ...]) -> bool:
    following = " ".join(words[start : start + 3])
    return any(following == p or following.startswith(p + " ") for p in phrases)


def _negation(words: list[str], i: int) -> str | None:
    before = set(words[max(0, i - 2) : i])
    if before & _CANCEL:
        return "cancel"
    if before & _UNDO:
        return "undo"
    return None


def _sound_follows(words: list[str], i: int) -> bool:
    """A sound word right after the verb, optionally after "lại" ("bật lại tiếng")."""
    j = i + 2 if i + 1 < len(words) and words[i + 1] == "lai" else i + 1
    return _starts_with_any(words, j, _SOUND)


def _english_switch(words: list[str], i: int) -> bool | None:
    """ "turn/switch ... on|off" within the next four words."""
    for word in words[i + 1 : i + 5]:
        if word in ("on", "off"):
            return word == "on"
    return None


def boolean_evidence(command: str) -> dict[str, set[bool]]:
    """The values of ``power`` and ``muted`` that ``command`` states."""
    found: dict[str, set[bool]] = {"power": set(), "muted": set()}
    for clause in _CLAUSE_SPLIT.split(_plain(command)):
        words = _WORD.findall(clause or "")
        climate_clause = bool(_TEMPERATURE_WORDS.search(clause or ""))
        sound_clause = bool(_VOLUME_ONLY.search(clause or ""))
        for i, word in enumerate(words):
            negation = _negation(words, i)
            if word in ("mute", "unmute"):
                if negation != "cancel":
                    found["muted"].add((word == "mute") != (negation == "undo"))
                continue
            if word in ("turn", "switch") and not sound_clause:
                value = _english_switch(words, i)
                if value is not None and negation is None:
                    found["power"].add(value)
                continue
            if word not in _ON_VERBS | _OFF_VERBS or negation == "cancel":
                continue
            on = word in _ON_VERBS
            if _sound_follows(words, i):
                # "tắt tiếng" -> muted; "bật/mở (lại) tiếng", "bỏ tắt tiếng" -> unmuted.
                found["muted"].add(not on if negation != "undo" else on)
            elif negation is None and (climate_clause or not sound_clause):
                found["power"].add(on)
    return found


def ungrounded_booleans(params: Mapping[str, Any], command: str) -> frozenset[str]:
    """Names of boolean parameters whose value ``command`` does not clearly state."""
    evidence = boolean_evidence(command)
    return frozenset(
        name
        for name, value in params.items()
        if isinstance(value, bool) and evidence.get(name, set()) != {value}
    )


def stated_conflicts(command: str) -> frozenset[str]:
    """Boolean settings that ``command`` itself states both ways (Task 5.1.1, B-04).

    "Tắt điều hòa và đặt điều hòa bật" states ``power`` off **and** on: whatever the model
    returns, the user must be asked. ``power`` counts only when the command names the
    climate ("Tắt đèn rồi bật quạt" is not about it); ``muted`` needs no device word,
    since its verbs already name the sound. Read from the command only, never the model.
    """
    evidence = boolean_evidence(command)
    found: set[str] = set()
    if evidence["power"] == {True, False} and _TEMPERATURE_WORDS.search(_plain(command)):
        found.add("power")
    if evidence["muted"] == {True, False}:
        found.add("muted")
    return frozenset(found)


# ------------------------------------------------------- volume direction (Task 5.1.1)
# ``direction`` (UP/DOWN) is kept only when the command says which way: "tăng", "lên",
# "to hơn", "up", "louder"... for UP; "giảm", "xuống", "nhỏ lại", "bớt", "down",
# "quieter"... for DOWN. Words in a clause about the climate only do not count
# ("Tăng nhiệt độ"). A negated word ("đừng tăng") states nothing; a command stating both
# ways is ambiguous: neither. Nothing is ever filled in.
CHOICE_PARAMS: Final = frozenset({"direction"})

_UP_WORDS: Final = frozenset({"tang", "len", "increase", "raise", "louder", "up"})
_DOWN_WORDS: Final = frozenset({"giam", "xuong", "bot", "decrease", "lower", "quieter", "down"})
_UP_AFTER: Final = {"to": frozenset({"hon", "ra"}), "lon": frozenset({"hon"})}
_DOWN_AFTER: Final = {"nho": frozenset({"lai", "di", "hon"}), "be": frozenset({"lai", "di"})}


def direction_evidence(command: str) -> set[str]:
    """The volume directions (``"UP"``/``"DOWN"``) that ``command`` states."""
    found: set[str] = set()
    for clause in _CLAUSE_SPLIT.split(_plain(command)):
        if not clause:
            continue
        if _TEMPERATURE_WORDS.search(clause) and not _VOLUME_ONLY.search(clause):
            continue  # "Tăng nhiệt độ": a climate direction, not a volume one.
        words = _WORD.findall(clause)
        for i, word in enumerate(words):
            following = words[i + 1] if i + 1 < len(words) else ""
            if word in _UP_WORDS or following in _UP_AFTER.get(word, ()):
                value = "UP"
            elif word in _DOWN_WORDS or following in _DOWN_AFTER.get(word, ()):
                value = "DOWN"
            else:
                continue
            if _negation(words, i) != "cancel":
                found.add(value)
    return found


def ungrounded_choices(params: Mapping[str, Any], command: str) -> frozenset[str]:
    """Names of choice parameters (``direction``) whose value ``command`` does not state."""
    stated = direction_evidence(command)
    return frozenset(
        name for name, value in params.items() if name in CHOICE_PARAMS and stated != {value}
    )


# ------------------------------------------- generic place words (Task 5.3, B-02)
# The model fills a missing place with a generic or pointing word taken from the command
# ("Tìm địa điểm" -> query "địa điểm"; "tới đó" -> destination "đó"). The word was said,
# but it names no place, so it counts as not said: removed, and the user is asked.
GENERIC_TEXT_PARAMS: Final = frozenset({"query", "destination", "origin", "place"})

_GENERIC_HEADS: Final = ("địa điểm", "nơi", "chỗ")
_POINTERS: Final = ("đó", "đây", "kia", "này", "ấy")
_STANDALONE_POINTERS: Final = ("đó", "đây", "kia")
_ENGLISH_GENERIC: Final = (
    "here",
    "there",
    "over here",
    "over there",
    "this place",
    "that place",
    "the place",
    "somewhere",
)
_GENERIC_ACCENTED: Final = frozenset(
    {*_GENERIC_HEADS, *_STANDALONE_POINTERS, *_ENGLISH_GENERIC}
    | {f"{head} {pointer}" for head in _GENERIC_HEADS for pointer in _POINTERS}
)
_TEXT_NON_WORD = re.compile(r"[\W_]+")


def _accented_words(text: str) -> str:
    """Casefold, NFC, invisible characters and punctuation removed; accents kept."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = unicodedata.normalize("NFC", t.casefold())
    return " ".join(_TEXT_NON_WORD.sub(" ", t).split())


# Without accents "cho" may be "chợ" (a market, a real place): it is never generic.
_GENERIC_PLAIN: Final = frozenset(_plain(v) for v in _GENERIC_ACCENTED) - {"cho"}


def is_generic_text(value: Any) -> bool:
    """True if the WHOLE value is only generic / pointing place words.

    Compared after normalisation (case, punctuation, spacing, Unicode form), never as a
    part of the value: "địa điểm du lịch Đà Lạt" and "nơi làm việc" are places. A value
    written with accents is compared with accents ("chợ" is not "chỗ"); a value written
    without accents is compared without them, except the ambiguous "cho".
    """
    if not isinstance(value, str):
        return False
    accented = _accented_words(value)
    if not accented:
        return False
    plain = _plain(accented)
    if accented != plain:
        return accented in _GENERIC_ACCENTED
    return plain in _GENERIC_PLAIN


def ungrounded_texts(params: Mapping[str, Any]) -> frozenset[str]:
    """Place parameters whose value is only a generic or pointing word."""
    return frozenset(
        name
        for name, value in params.items()
        if name in GENERIC_TEXT_PARAMS and is_generic_text(value)
    )


def ungrounded_params(params: Mapping[str, Any], command: str) -> frozenset[str]:
    """Numbers, booleans, directions the user did not say, and generic place words
    (Task 5.3): to be removed, never used."""
    return (
        ungrounded_numbers(params, command)
        | ungrounded_booleans(params, command)
        | ungrounded_choices(params, command)
        | ungrounded_texts(params)
    )
