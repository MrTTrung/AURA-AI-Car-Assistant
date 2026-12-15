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
