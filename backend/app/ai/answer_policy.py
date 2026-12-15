"""Unverified figures in free answers (Task 4.5, bug B-07).

AURA has no verified source for traffic laws, fines or vehicle specifications, and the
local model invents them ("140 km/h" on Vietnamese expressways, "0,35 mg/lít" alcohol
limit, "110 mã lực"). The answer prompt asks the model not to give such figures; this
module is the deterministic backstop applied to every ``GENERAL_QUESTION`` answer:

* A sentence that states a figure with a regulated or specification unit (speed, money,
  alcohol, pressure, power, volume, distance in metres, seconds, years/months, percent)
  is removed, unless that number was written by the user in the question.
* If anything was removed, one fixed sentence is added telling the user to check road
  signs, the current regulations or the manufacturer's documentation.
* Sentences without such figures are kept as they are, so ordinary knowledge answers
  ("ABS là gì?") are not changed.

It only removes text; it never adds a figure or a claim.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final, Literal

Language = Literal["vi", "en"]

CAUTION: Final = {
    "vi": "Mình không đưa ra con số cụ thể vì chưa có nguồn dữ liệu đã xác minh; bạn hãy "
    "kiểm tra biển báo, quy định hiện hành hoặc tài liệu của nhà sản xuất xe.",
    "en": "I won't give a specific figure because I have no verified source; please check "
    "road signs, current regulations or your vehicle manufacturer's documentation.",
}

_UNITS: Final = (
    r"km\s*/\s*h|km\s*/\s*gio|kmh|kph|mph"  # speed
    r"|trieu|nghin|ngan|dong(?!\s*co)|vnd|usd|do la|dollars?|\$"  # money (not "động cơ")
    r"|(?:mg|miligam|g)\s*/\s*(?:lit|l|ml|100\s*ml)|mg|miligam|‰|%|phan tram|percent"  # alcohol, %
    r"|psi|bar|kpa"  # pressure
    r"|ma luc|hp|kw|nm|horsepower"  # power, torque
    r"|lit|l|liters?|litres?|gallons?"  # volume
    r"|m|met|meters?|metres?|feet|ft"  # distance (not km: service intervals)
    r"|giay|s|seconds?|secs?"  # time
    r"|nam|thang|years?|months?"  # periods (inspection, replacement)
)
_FIGURE = re.compile(rf"(?<![\w.,])(\d+(?:[.,]\d+)*)\s*(?:{_UNITS})(?![\w/])")
_MONEY_BEFORE = re.compile(r"(?:\$|usd)\s*(\d+(?:[.,]\d+)*)")
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _sentences(text: str) -> list[str]:
    """Split after . ! ? only when the next part starts a sentence (not "U.S. highways")."""
    parts: list[str] = []
    for piece in _SENTENCE_END.split(text.strip()):
        if parts and piece and not (piece[0].isupper() or piece[0].isdigit()):
            parts[-1] = f"{parts[-1]} {piece}"
        elif piece:
            parts.append(piece)
    return parts


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def unverified_figures(sentence: str, question: str) -> list[str]:
    """Figures with a regulated/specification unit in ``sentence`` not said in ``question``."""
    plain = _plain(sentence)
    said = set(_DIGITS.findall(_plain(question)))
    figures = [m.group(1) for m in _FIGURE.finditer(plain)]
    figures += [m.group(1) for m in _MONEY_BEFORE.finditer(plain)]
    return [number for number in figures if number not in said]


def remove_unverified_figures(answer: str, question: str, language: Language) -> str:
    """``answer`` without the sentences stating unverified figures, plus a caution."""
    sentences = _sentences(answer)
    kept = [s for s in sentences if not unverified_figures(s, question)]
    if len(kept) == len(sentences):
        return answer
    return " ".join([*kept, CAUTION[language]])
