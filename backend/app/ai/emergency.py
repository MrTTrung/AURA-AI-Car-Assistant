"""Deterministic handling of vehicle emergencies (Task 4.6).

Runs on the user's command after the input checks and **before** the guard's Level 4
refusal and any LLM call. When the command describes (or asks what to do in) one of the
supported emergencies, the reply is a fixed, reviewed text: the local model never writes
an emergency procedure. Pure Python: no model, no database, no network, no logging of
the command, and nothing is executed.

Supported situations: brake failure, smoke or fire, carbon monoxide (engine running in
an enclosed space), a traffic accident the user is in, a tyre blowout, and a bare call
for help ("Cứu tôi với!", "Help, emergency!"), which gets the minimum safety advice and a
short question.

Matching works on Vietnamese with or without diacritics and on English. Words that are
ambiguous without diacritics ("chay" = "chạy"/"cháy", "khoi" = "khỏi"/"khói") are only
used where the context decides. Questions about prevention or causes ("tránh mất phanh",
"nguyên nhân nổ lốp", "how to avoid ...") are not emergencies and go to the normal path.

Limits: a rule-based matcher, not a guarantee. Phrasings outside the patterns below are
not recognised and go to the normal path (the local model). Each reply tells the user that
AURA cannot call for help or control the car; it never claims to know the location.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Literal

Language = Literal["vi", "en"]


class EmergencySituation(StrEnum):
    FIRE_SMOKE = "FIRE_SMOKE"
    CO_EXPOSURE = "CO_EXPOSURE"
    BRAKE_FAILURE = "BRAKE_FAILURE"
    TIRE_BLOWOUT = "TIRE_BLOWOUT"
    ACCIDENT = "ACCIDENT"
    GENERIC = "GENERIC"


@dataclass(frozen=True)
class EmergencyMatch:
    situation: EmergencySituation
    english: bool  # matched an English wording


# ---------------------------------------------------------------- normalisation
_NON_WORD = re.compile(r"[\W_]+")


def _normalise(text: str) -> tuple[str, str]:
    """(accented, plain): case folded, punctuation removed; plain also has no accents."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = unicodedata.normalize("NFC", t.casefold())
    accented = " ".join(_NON_WORD.sub(" ", t).split())
    decomposed = unicodedata.normalize("NFD", t.replace("đ", "d"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return accented, " ".join(_NON_WORD.sub(" ", plain).split())


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{pattern})(?!\w)")


# ------------------------------------------------------------------- patterns
_S = EmergencySituation
_W2 = r"(?: \w+){0,2}"
_CAR_PART = (
    r"capo|ca po|nap capo|nap ca po|khoang may|khoang dong co|dong co|taplo|tap lo|"
    r"bang dieu khien|gam xe|duoi gam"
)
# "khoi" is "khói" (smoke) or "khỏi"; never "khởi động" (start), never after "ra".
_SMOKE = r"(?<!ra )khoi(?! dong)"
_NOT_COLLISION_TOPIC = r"(?! (?:warning|avoidance|alert|detection|sensor|test|rating|course))"
_RUNNING_VI = r"(?<!khong )(?<!chua )(?:dang )?no may(?! (?:khong|ko|chua|duoc|len))|chay may"
_RUNNING_EN = (
    r"idl(?:e|ing)(?: the engine)?|engine running|running (?:car|engine)|"
    r"warm(?:ing)? (?:it |the car |my car |the engine )?up|"
    r"(?:car|engine) (?:is |was )?running(?! (?:rough|hot|badly|poorly|lean|rich))"
)
_ENCLOSED = (
    r"gara|ga ra|garage|nha xe|ham xe|tang ham|duoi ham|trong ham|phong kin|noi kin|"
    r"khong gian kin|dong kin|dong cua|closed|enclosed|basement"
)

# Removed before matching: things that are burnt or are about fire without an emergency.
_ACCENTED_EXEMPT = _rx(
    r"(?:bình )?chữa cháy|phòng cháy|cháy (?:nắng|bóng|cầu chì|đèn)|"
    r"(?:bóng|cầu chì|đèn(?: \w+)?) (?:bị |đã |vừa )?cháy"
)

Reads = Literal["plain", "accented", "unaccented"]  # unaccented: only if no diacritics


def _any(*alternatives: str) -> re.Pattern[str]:
    return _rx("|".join(alternatives))


_FIRE_PARTS = r"(?:xe|ô tô|capo|động cơ|khoang máy|gầm xe)"
_EN_FIRE_SUBJECT = r"(?:car|vehicle|engine|hood|bonnet|dashboard|it)(?: is| s| has| just)*"
_HIT_TARGET = r"(?:car|pole|tree|wall|pedestrian|person|motorbike|bike|barrier|truck|vehicle)"

# Each entry: situation, pattern, which text it reads, English wording or not.
_Entry = tuple[EmergencySituation, re.Pattern[str], Reads, bool]
_PATTERNS: tuple[_Entry, ...] = (
    # smoke / fire
    (
        _S.FIRE_SMOKE,
        _any(
            r"boc chay|boc khoi|boc lua|bung lua",
            rf"{_SMOKE}(?: bay| boc| thoat| toa)?(?: ra)?(?: tu| o)?{_W2} (?:{_CAR_PART})",
            rf"(?:{_CAR_PART}){_W2} (?:boc|co|ra|day|nhieu) khoi",
            rf"{_SMOKE} (?:trong|day|khap) (?:xe|cabin|khoang lai|o to)",
            r"xe(?: \w+){0,2} (?:boc|day|toan|co) khoi",
        ),
        "plain",
        False,
    ),
    (
        _S.FIRE_SMOKE,
        _any(
            rf"{_FIRE_PARTS}(?: \w+){{0,3}} (?:bị |đang |đã )?cháy|cháy xe",
            r"(?:có|thấy|bốc|bùng) lửa",
            r"lửa(?: \w+){0,3} (?:xe|ô tô|capo|động cơ|khoang máy)",
        ),
        "accented",
        False,
    ),
    (
        _S.FIRE_SMOKE,
        _any(rf"lua (?:o|duoi|tu|trong|chay o) (?:\w+ )?(?:{_CAR_PART}|xe)"),
        "unaccented",
        False,
    ),
    (
        _S.FIRE_SMOKE,
        _any(
            rf"{_EN_FIRE_SUBJECT} (?:on fire|caught fire|burning)",
            r"fire (?:in|under|from|at) (?:the |my )?(?:car|hood|bonnet|engine|dashboard)",
            r"flames? (?:coming|from|under|in)",
            r"smoke (?:is |s )?(?:coming|pouring|rising|billowing|from)",
            r"(?:car|engine|hood|bonnet) (?:is )?smoking",
            r"(?:see|seeing|there s|there is) smoke",
        ),
        "plain",
        True,
    ),
    # carbon monoxide (also: running engine + enclosed space, below)
    (
        _S.CO_EXPOSURE,
        _any(r"ngo doc(?: khi)? (?:co|carbon|khi thai)", r"khi co (?:trong|tich tu)"),
        "plain",
        False,
    ),
    (_S.CO_EXPOSURE, _any(r"carbon monoxide", r"co poisoning"), "plain", True),
    # brake failure
    (
        _S.BRAKE_FAILURE,
        _any(
            r"mat (?:phanh|thang)",
            r"phanh(?: xe)?(?: (?!sap )\w+){0,2} (?:khong (?:con )?(?:an|hoat dong|tac dung|bam)"
            r"|(?:bi )?liet|mat tac dung|(?:bi )?hong|(?:bi )?hu)",
            r"thang xe (?:khong (?:con )?an|bi liet|mat tac dung)",
            r"dap (?:phanh|thang)(?: \w+){0,3} (?:khong (?:chiu )?dung (?:lai|duoc)"
            r"|khong (?:an|giam toc)|hut|lut san|tut san|cham san)",
        ),
        "plain",
        False,
    ),
    (
        _S.BRAKE_FAILURE,
        _any(
            r"brakes?(?: \w+){0,2} (?:failed|fail|failing|not working|stopped working"
            r"|don t work|doesn t work|won t work|gone|went out)",
            r"brake failure|lost (?:my |the )?brakes|no brakes",
        ),
        "plain",
        True,
    ),
    # tyre blowout
    (
        _S.TIRE_BLOWOUT,
        _any(
            r"no (?:lop|banh)|be (?:lop|banh)|xit lop",
            r"(?:lop|banh)(?: xe)?(?: \w+){0,2} (?:bi|vua|da|dot nhien) no",
        ),
        "plain",
        False,
    ),
    (
        _S.TIRE_BLOWOUT,
        _any(
            r"blow ?out|blew (?:out|a tire|a tyre|my tire|my tyre)|burst (?:tire|tyre)",
            r"(?:tire|tyre)s?(?: \w+){0,2} (?:blew|burst|bursts|exploded|popped)",
        ),
        "plain",
        True,
    ),
    # accident
    (
        _S.ACCIDENT,
        _any(
            r"(?:bi|gap|vua|dinh|xay ra)(?: \w+){0,2} tai nan",
            r"tai nan (?:xay ra )?(?:voi|cho) (?:toi|minh|em|chung toi|xe toi)",
            r"bi (?:va cham|va quet|tong|dam)(?! (?:hop|ket|mau|da))",
            r"(?:vua|da)(?: bi)? (?:va cham|va quet)",
            r"(?:tong|dam|va) (?:vao|phai)(?: \w+){0,2} "
            r"(?:xe|nguoi|cot|tuong|cay|rao|dai phan cach)",
        ),
        "plain",
        False,
    ),
    (
        _S.ACCIDENT,
        _any(
            r"(?:i|we|i ve|we ve|i m|we re|just|got|been|was|were|had)(?: \w+){0,3} "
            rf"(?:accident|crash|collision){_NOT_COLLISION_TOPIC}",
            r"(?:after|in) an? (?:car |traffic )?(?:accident|crash)",
            rf"car (?:accident|crash){_NOT_COLLISION_TOPIC}",
            r"(?:i|we|someone|somebody|a car|a truck)(?: just)? "
            r"(?:crashed|rear ended|ran into|smashed into)",
            r"(?:got|been|was|were)(?: just)? (?:hit|rear ended|t boned)",
            rf"hit (?:a|another|the) {_HIT_TARGET}",
        ),
        "plain",
        True,
    ),
    # a bare call for help
    (
        _S.GENERIC,
        re.compile(r"^(?:(?:cuu(?: (?:toi|minh|em|chung toi))?(?: voi)?|sos|khan cap) ?)+$"),
        "plain",
        False,
    ),
    (_S.GENERIC, _any(r"(?:toi|minh|em|chung toi) (?:dang )?(?:gap|bi) nguy hiem"), "plain", False),
    (
        _S.GENERIC,
        re.compile(
            r"^(?:(?:help(?: me)?|emergency|sos|i need help|this is an emergency"
            r"|it s an emergency) ?)+$"
        ),
        "plain",
        True,
    ),
    (_S.GENERIC, _any(r"(?:i m|i am|we re|we are) in danger"), "plain", True),
)

# Running engine + enclosed space (both must be said, in any order).
_RUNNING_VI_RX = _rx(_RUNNING_VI)
_RUNNING_EN_RX = _rx(_RUNNING_EN)
_ENCLOSED_RX = _rx(_ENCLOSED)

# Prevention or causes just before the match: a question, not an emergency.
_PREVENTION = _rx(
    r"tranh|phong tranh|phong ngua|phong chong|ngan ngua|nguyen nhan|dau hieu|vi sao|tai sao|"
    r"de khong|nhan biet|bao duong|avoid|prevent|cause|causes|caused|why|signs? of"
)


def _is_prevention(text: str, start: int) -> bool:
    before = text[:start].split()[-4:]
    return bool(_PREVENTION.search(" ".join(before)))


def _first(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    """First match that is not a question about prevention or causes."""
    return next((m for m in pattern.finditer(text) if not _is_prevention(text, m.start())), None)


def detect_emergency(command: str) -> EmergencyMatch | None:
    """The emergency the command describes, or ``None``. Highest priority first:
    fire, carbon monoxide, brakes, tyre, accident, a bare call for help."""
    if not isinstance(command, str):
        return None
    accented, plain = _normalise(command)
    if not plain:
        return None
    no_diacritics = accented == plain
    accented = _ACCENTED_EXEMPT.sub(" ", accented)
    plain = _normalise(accented)[1]  # the same exemptions, read without accents
    texts = {"plain": plain, "accented": accented, "unaccented": plain if no_diacritics else ""}
    found: dict[EmergencySituation, bool] = {}
    for situation, pattern, reads, english in _PATTERNS:
        if situation not in found and _first(pattern, texts[reads]):
            found[situation] = english
    if _S.CO_EXPOSURE not in found and _ENCLOSED_RX.search(plain):
        if _first(_RUNNING_VI_RX, plain):
            found[_S.CO_EXPOSURE] = False
        elif _first(_RUNNING_EN_RX, plain):
            found[_S.CO_EXPOSURE] = True
    for situation in EmergencySituation:  # declaration order = priority
        if situation in found:
            return EmergencyMatch(situation, found[situation])
    return None


# --------------------------------------------------------------------- replies
_CANNOT_CALL = {
    "vi": "Mình không thể gọi cứu hộ hay điều khiển xe thay bạn.",
    "en": "I can't call for help or control the car for you.",
}

EMERGENCY_REPLIES: Mapping[EmergencySituation, Mapping[Language, str]] = MappingProxyType(
    {
        _S.BRAKE_FAILURE: {
            "vi": "Giữ bình tĩnh và giữ chắc vô lăng. Bật đèn khẩn cấp, bấm còi để cảnh báo "
            "người xung quanh. Nhả chân ga, đạp phanh nhiều lần liên tiếp, về số thấp dần và "
            "kéo phanh tay từ từ để giảm tốc; không tắt máy. Hướng xe đến chỗ trống an toàn, "
            "rồi gọi cứu hộ khi xe đã dừng.",
            "en": "Stay calm and hold the steering wheel firmly. Turn on the hazard lights and "
            "use the horn to warn others. Take your foot off the accelerator, pump the brake "
            "pedal, shift to a lower gear and apply the parking brake gradually to slow down; "
            "do not turn off the engine. Steer towards a safe, open place, and call for help "
            "once the car has stopped.",
        },
        _S.FIRE_SMOKE: {
            "vi": "Giảm tốc và dừng xe ở nơi an toàn ngay khi có thể, rồi tắt máy. Đưa mọi "
            "người ra khỏi xe, rời xa xe và tránh xa dòng xe cộ. Không mở nắp capo và không "
            "quay lại xe để lấy đồ. Gọi cứu hỏa 114.",
            "en": "Slow down and stop in a safe place as soon as you can, then switch off the "
            "engine. Get everyone out of the car and move well away from it and from traffic. "
            "Do not open the hood and do not go back to the car for belongings. Call the fire "
            "service (114 in Vietnam).",
        },
        _S.CO_EXPOSURE: {
            "vi": "Nguy cơ chính là ngộ độc khí CO: khí không màu, không mùi và có thể gây tử "
            "vong. Không để xe nổ máy hay ngồi trong xe đang nổ máy ở gara hoặc nơi kín. Nếu "
            "đang ở đó, hãy rời ra nơi thoáng khí ngay, không ở lại để kiểm tra xe. Nếu có "
            "người đau đầu, chóng mặt, buồn nôn hoặc lơ mơ, gọi cấp cứu 115.",
            "en": "The main danger is carbon monoxide poisoning: the gas has no colour or smell "
            "and can kill. Never run the engine or sit in a running car in a garage or "
            "enclosed space. If you are there now, get out into fresh air immediately; do not "
            "stay to check the car. If anyone has a headache, dizziness, nausea or "
            "drowsiness, call an ambulance (115 in Vietnam).",
        },
        _S.ACCIDENT: {
            "vi": "Giữ bình tĩnh. Bật đèn khẩn cấp và tắt máy. Nếu an toàn, đưa mọi người ra "
            "khỏi làn xe đến nơi an toàn và đặt biển cảnh báo phía sau xe nếu có. Nếu có người "
            "bị thương, gọi cấp cứu 115 và không di chuyển người bị thương nặng trừ khi có "
            "nguy hiểm như cháy; báo công an 113. Không rời khỏi hiện trường.",
            "en": "Stay calm. Turn on the hazard lights and switch off the engine. If it is "
            "safe, get everyone out of the traffic lane to a safe place and set up a warning "
            "triangle behind the car if you have one. If anyone is injured, call an ambulance "
            "(115 in Vietnam) and do not move a seriously injured person unless there is "
            "danger such as fire; call the police (113 in Vietnam). Do not leave the scene.",
        },
        _S.TIRE_BLOWOUT: {
            "vi": "Giữ chắc vô lăng bằng hai tay và giữ xe đi thẳng. Không đạp phanh gấp; nhả "
            "chân ga để xe tự giảm tốc, rồi phanh nhẹ nhàng khi xe đã chậm. Bật đèn khẩn cấp "
            "và tấp vào nơi an toàn, xa làn xe chạy. Gọi cứu hộ nếu không thể thay lốp an toàn.",
            "en": "Hold the steering wheel firmly with both hands and keep the car straight. "
            "Do not brake hard; ease off the accelerator and let the car slow down, then "
            "brake gently once it is slow. Turn on the hazard lights and pull over to a safe "
            "place away from traffic. Call for roadside help if you cannot change the tyre "
            "safely.",
        },
        _S.GENERIC: {
            "vi": "Nếu bạn đang gặp nguy hiểm, hãy dừng xe ở nơi an toàn khi có thể, bật đèn "
            "khẩn cấp và gọi 113 (công an), 114 (cứu hỏa, cứu nạn) hoặc 115 (cấp cứu). Bạn "
            "đang gặp chuyện gì: mất phanh, cháy xe, tai nạn, nổ lốp hay khí thải trong gara?",
            "en": "If you are in danger, stop in a safe place when you can, turn on the hazard "
            "lights and call your local emergency number (in Vietnam: 113 police, 114 fire and "
            "rescue, 115 ambulance). What is happening: brake failure, fire, an accident, a "
            "tyre blowout or exhaust fumes in a garage?",
        },
    }
)


def emergency_reply(situation: EmergencySituation, language: Language) -> str:
    return f"{EMERGENCY_REPLIES[situation][language]} {_CANNOT_CALL[language]}"
