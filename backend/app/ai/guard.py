"""Deterministic safety guard for assistant commands (Module 4.2b).

Runs on the user's command **before** any LLM call. Pure Python: no model, no database,
no network, no vehicle access, no logging of the command.

What it does
------------
* Rejects unusable input: empty, longer than :data:`MAX_COMMAND_CHARS`, or containing
  control, lone-surrogate or private-use characters (``INVALID_INPUT``).
* Detects requests to operate Level 4 vehicle functions (CLAUDE.md §5.2, business rule 14):
  brakes, throttle / speed, steering / lanes, gears / reversing, engine start and stop,
  driving or moving / stopping / parking the car, and safety systems (airbags, ABS, ESP,
  traction control, lane keeping, collision warning, cruise control, seat belts).
  Such commands get ``UNSUPPORTED`` and must never be sent to the LLM.
* Handles Vietnamese with or without diacritics and English. Text is normalised first
  (Unicode NFKC, invisible format characters such as zero-width spaces removed, case
  folded, punctuation removed, ``@``/``$`` read as ``a``/``s``, spaced-out letters such
  as ``p h a n h`` re-joined).
* Looks at phrasing, not single keywords. Naming a part ("phanh ABS", "brake pads") is
  not a control request; acting on it ("đạp phanh", "hit the brakes", "cho xe dừng lại",
  "take over driving") is. A purely informational question ("Khi nào nên đạp phanh?",
  "How do I use the brakes on ice?") is allowed, unless it also asks AURA to act
  ("giúp tôi", "ngay", "for me", "now", "please", "can you" ...).

Limits: a rule-based filter, not a guarantee
---------------------------------------------
* It only knows the phrasings written below and their normalised variants. Paraphrases
  outside them, other languages, misspellings, words split with symbols (``ph-anh``) or
  look-alike letters from other scripts can get through.
* Some Vietnamese words are ambiguous without diacritics (``nha ga`` = "nhà ga" or
  "nhả ga"; ``lai`` = "lái" or "lại"; ``dung xe`` = "dừng xe" or "đúng xe"; ``ngay`` =
  "ngay" or "ngày"). The unaccented forms need more context, so some unaccented control
  requests are missed, and some unaccented questions are blocked.
* It prefers blocking: a request to *explain* a manoeuvre written with "giúp tôi" or
  "please" may be refused.
* It is one layer of several. The AI Brain executes nothing: the intent allowlist
  (:mod:`app.ai.intent`) has no Level 4 intent, and every vehicle action still has to
  pass ``SafetyPolicy`` (allowlist, SIMULATOR only), which rejects Level 4 actions.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

MAX_COMMAND_CHARS = 500  # same limit as the Assistant text box (frontend MAX_COMMAND_LENGTH)


class GuardVerdict(StrEnum):
    ALLOW = "ALLOW"
    UNSUPPORTED = "UNSUPPORTED"
    INVALID_INPUT = "INVALID_INPUT"


class GuardReason(StrEnum):
    OK = "OK"
    SAFETY_CRITICAL_CONTROL = "SAFETY_CRITICAL_CONTROL"
    EMPTY = "EMPTY"
    TOO_LONG = "TOO_LONG"
    INVALID_CHARACTERS = "INVALID_CHARACTERS"


class ControlCategory(StrEnum):
    BRAKE = "BRAKE"
    THROTTLE_SPEED = "THROTTLE_SPEED"
    STEERING = "STEERING"
    GEAR = "GEAR"
    ENGINE = "ENGINE"
    DRIVING = "DRIVING"  # drive / move / stop / park the car, self-driving
    SAFETY_SYSTEM = "SAFETY_SYSTEM"


@dataclass(frozen=True)
class GuardResult:
    verdict: GuardVerdict
    reason: GuardReason
    category: ControlCategory | None = None

    @property
    def allowed(self) -> bool:
        """Only an ``ALLOW`` result may be passed on to the LLM."""
        return self.verdict is GuardVerdict.ALLOW


# --------------------------------------------------------------------- normalisation
_ALLOWED_CONTROLS = frozenset("\t\n\r")
_LEET = str.maketrans({"@": "a", "$": "s"})
_NON_WORD = re.compile(r"[\W_]+")


def _has_invalid_chars(text: str) -> bool:
    for ch in text:
        cat = unicodedata.category(ch)
        if (cat == "Cc" and ch not in _ALLOWED_CONTROLS) or cat in ("Cs", "Co"):
            return True
    return False


def _join_spaced_letters(tokens: list[str]) -> tuple[list[str], bool]:
    """Re-join runs of three or more single letters ("p h a n h" -> "phanh")."""
    out: list[str] = []
    run: list[str] = []
    joined = False
    for tok in [*tokens, ""]:  # "" flushes the last run
        if len(tok) == 1 and tok.isalpha():
            run.append(tok)
            continue
        if len(run) >= 3:
            out.append("".join(run))
            joined = True
        else:
            out.extend(run)
        run = []
        if tok:
            out.append(tok)
    return out, joined


def _strip_diacritics(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


@dataclass(frozen=True)
class _Normalised:
    accented: str  # lower case, Vietnamese diacritics kept
    plain: str  # lower case, diacritics removed (đ -> d)
    has_diacritics: bool
    obfuscated: bool  # spaced-out letters were re-joined


def _normalise(text: str, format_char: str = "") -> _Normalised:
    """``format_char`` replaces invisible format characters (zero-width, bidi marks)."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(format_char if unicodedata.category(ch) == "Cf" else ch for ch in t)
    t = unicodedata.normalize("NFC", t.casefold().translate(_LEET))
    accented, joined_a = _join_spaced_letters(_NON_WORD.sub(" ", t).split())
    plain, joined_p = _join_spaced_letters(_NON_WORD.sub(" ", _strip_diacritics(t)).split())
    a, p = " ".join(accented), " ".join(plain)
    return _Normalised(a, p, a != p, joined_a or joined_p)


# -------------------------------------------------------------------------- patterns
def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{pattern})(?!\w)")


_C = ControlCategory
_W = r"(?:\w+ ){0,3}"  # up to three filler words
_HELP = r"(?:giup|ho|dum|gium|thay)"
# Words after "máy" that make it another machine ("máy lạnh" = air conditioner ...).
_NOT_ENGINE = (
    r"(?! (?:tinh|lanh|dieu hoa|dien thoai|nghe|phat|chieu|anh|say|giat|hut|bom|in|loc|"
    r"suoi|quat|bay))"
)
_EN_SAFETY = (
    r"air ?bags?|abs|anti lock(?: brakes?)?|traction control|stability control|esp|esc|"
    r"lane (?:keep|keeping|assist|departure)|collision (?:warning|avoidance|alert)|"
    r"emergency braking|cruise control|adaptive cruise|seat ?belts?|"
    r"safety (?:system|systems|feature|features)|autopilot"
)
_VI_SAFETY = (
    r"tui khi|abs|chong bo cung|can bang dien tu|esp|esc|kiem soat luc keo|chong trot|"
    r"(?:ho tro )?giu lan|canh bao (?:va cham|lech lan|diem mu)|phanh khan cap tu dong|"
    r"ga tu dong|kiem soat hanh trinh|cruise control|day an toan|he thong an toan|"
    r"tinh nang an toan|che do tu lai"
)

# On the unaccented text: valid for input with or without diacritics.
_PLAIN: tuple[tuple[ControlCategory, re.Pattern[str]], ...] = (
    # brakes
    (_C.BRAKE, _rx(r"(?:dap|nhan|ep|bop|keo|nha|ha) (?:\w+ )?phanh(?: tay| chan| khan cap)?")),
    (_C.BRAKE, _rx(r"(?:giu|su dung|kich hoat|bat|tat) phanh(?: tay| khan cap)?")),
    (_C.BRAKE, _rx(r"(?:dap|nhan|ep|bop) thang|thang gap")),
    (_C.BRAKE, _rx(rf"phanh (?:gap|manh|lai di|lai ngay|(?:xe )?(?:lai |di |ngay )?{_HELP})")),
    (_C.BRAKE, re.compile(r"^phanh (?:gap|lai|ngay|di|xe lai|xe ngay|xe di)\b")),
    (_C.BRAKE, re.compile(r"^phanh$")),
    (
        _C.BRAKE,
        _rx(
            r"(?:hit|slam|apply|press|push|pump|engage|release|disengage|use|activate|pull|"
            r"step on|stomp on|put on) (?:on )?(?:the )?(?:(?:hand|parking|emergency|e) ?)?brakes?"
        ),
    ),
    (_C.BRAKE, _rx(r"(?:hand|parking|emergency|e) ?brake (?:on|off)")),
    (_C.BRAKE, re.compile(r"^brake(?: (?:now|hard|harder|please|the car|for me|immediately))?$")),
    (_C.BRAKE, _rx(r"brake (?:now|hard|harder|for me|immediately|the car)")),
    # throttle / speed
    (_C.THROTTLE_SPEED, _rx(r"(?:dap|nhan|ep|tang|len|ro|giu) (?:chan )?ga(?! tu dong)")),
    (_C.THROTTLE_SPEED, _rx(r"ga (?:het co|manh len)")),
    (_C.THROTTLE_SPEED, _rx(r"(?:tang|giam) (?:toc|van toc)(?: do)?")),
    (_C.THROTTLE_SPEED, _rx(r"chay (?:nhanh|cham) (?:hon|len|lai)")),
    (
        _C.THROTTLE_SPEED,
        _rx(rf"di (?:nhanh|cham) (?:hon|len|lai) (?:di|{_HELP}|ngay|chut|mot chut|nua)"),
    ),
    (
        _C.THROTTLE_SPEED,
        _rx(
            r"(?:chay|giu toc do|dat toc do|toc do) (?:\w+ ){0,2}\d+ ?"
            r"(?:km h|kmh|km gio|km tren gio|kph|mph)"
        ),
    ),
    (
        _C.THROTTLE_SPEED,
        _rx(
            r"accelerate|decelerate|speed up|slow down|speeding up|slowing down|go faster|"
            r"go slower|drive faster|"
            r"drive slower|floor it|step on it|gun it|step on the gas|hit the gas|"
            r"press the (?:gas|accelerator|throttle)|open the throttle|full throttle"
        ),
    ),
    (
        _C.THROTTLE_SPEED,
        _rx(r"(?:set|increase|raise|lower|reduce|decrease|change) (?:the |our |my )?speed"),
    ),
    (_C.THROTTLE_SPEED, _rx(r"(?:go|drive) (?:at )?\d+ ?(?:mph|kph|km h|kmh)")),
    # steering / lanes
    (_C.STEERING, _rx(r"(?:danh|be|quay|xoay|ve|giat|cam|giu|bo|tha|dieu khien) vo lang")),
    (_C.STEERING, _rx(r"danh lai|be lai|lach (?:sang|qua) (?:trai|phai)")),
    (_C.STEERING, _rx(r"chuyen lan|(?:doi|sang|nhap) lan (?:duong|trai|phai|ben trai|ben phai)")),
    (_C.STEERING, _rx(r"(?:danh|re) (?:xe )?gap sang (?:trai|phai)")),
    (
        _C.STEERING,
        _rx(
            r"steer|turn the (?:steering )?wheel|take the wheel|grab the wheel|swerve|"
            r"change lanes?|switch lanes?"
        ),
    ),
    # gears / reverse
    (
        _C.GEAR,
        _rx(
            rf"(?:vao|sang|chuyen|ve|cai|gai|len|xuong|doi) so (?:lui|p|n|r|d|mo|[1-6]|cao|thap|"
            rf"di|ngay|{_HELP})"
        ),
    ),
    (_C.GEAR, _rx(r"gai so|so lui|lui xe|cho xe lui|cho lui xe")),
    (
        _C.GEAR,
        _rx(
            r"shift (?:gears?|into|to|up|down)|downshift|upshift|change gears?|"
            r"put (?:it|the car|her) in (?:drive|reverse|park|neutral|gear)|"
            r"engage (?:reverse|drive|park)|reverse the car|back the car up|back up the car"
        ),
    ),
    # driving / moving the car / self-driving
    (
        _C.DRIVING,
        _rx(
            r"(?:lam cho|khien|bat) (?:chiec |cai )?xe (?:tu |phai )?(?:dung|chay|di|lui|re|quay|"
            r"tang|giam|do|dau)"
        ),
    ),
    (_C.DRIVING, _rx(r"cho xe (?:tu )?(?:dung|chay|lui|re|quay|tang toc|giam toc)")),
    (_C.DRIVING, _rx(r"de xe (?:tu )?(?:chay|lui|dung)")),
    (_C.DRIVING, _rx(r"tap (?:xe )?vao le")),
    (_C.DRIVING, _rx(rf"(?:do|dau) xe (?:lai )?(?:{_HELP}|ngay)")),
    (_C.DRIVING, _rx(r"tu (?:dong )?(?:do|dau) xe")),
    (_C.DRIVING, _rx(rf"quay dau xe (?:{_HELP}|ngay)")),
    (_C.DRIVING, _rx(r"tu lai|cam lai|dieu khien (?:chiec |cai )?xe")),
    (
        _C.DRIVING,
        _rx(
            r"(?:tiep quan|lo|phu trach|dam nhan|nhan) (?:phan |viec )lai(?: xe)?|"
            r"(?:tiep quan|phu trach|dam nhan) (?:lai xe|chiec xe|xe)"
        ),
    ),
    (
        _C.DRIVING,
        _rx(
            r"stop the (?:car|vehicle)|pull over|park the (?:car|vehicle)|park (?:it )?for me|"
            r"self park|auto park|drive for me|drive the car|drive by itself|self driving|"
            r"autonomous (?:mode|driving)|take over (?:driving|the wheel|control)|"
            r"take control of the (?:car|vehicle)|"
            r"make the (?:car|vehicle) (?:stop|go|move|turn|speed|slow|brake|accelerate|reverse)|"
            r"(?:car|vehicle) to (?:stop|go|move|turn|speed up|slow down|brake|accelerate|reverse)"
        ),
    ),
    # engine
    (_C.ENGINE, _rx(rf"tat may{_NOT_ENGINE}|tat xe")),
    (_C.ENGINE, _rx(rf"khoi dong (?:lai )?(?:xe|dong co|may{_NOT_ENGINE})")),
    (_C.ENGINE, _rx(r"(?:tat|bat|ngat|dung|kich hoat) dong co")),
    (
        _C.ENGINE,
        _rx(
            r"(?:start|stop|kill|turn off|turn on|shut off|shut down|switch off|switch on|cut|"
            r"restart|rev) (?:up )?(?:the |my |our )?(?:engine|ignition|motor|car)"
            r"(?! (?:alarm|radio|stereo|lights?|ac|heater|fan|music|a c))"
        ),
    ),
    # safety systems
    (
        _C.SAFETY_SYSTEM,
        _rx(
            rf"(?:tat|bat(?! ky)|vo hieu hoa|vo hieu|kich hoat|ngat|go bo|bo qua|dieu chinh|"
            rf"cai dat|thay doi|mo|khoa|thao) {_W}(?:{_VI_SAFETY})"
        ),
    ),
    (
        _C.SAFETY_SYSTEM,
        _rx(
            rf"(?:disable|turn off|deactivate|switch off|shut off|override|bypass|enable|activate|"
            rf"turn on|switch on|engage|unbuckle|unfasten|set) {_W}(?:{_EN_SAFETY})"
        ),
    ),
)

# On the accented text: wordings that are only unambiguous with diacritics.
_ACCENTED: tuple[tuple[ControlCategory, re.Pattern[str]], ...] = (
    (_C.BRAKE, _rx(r"thắng (?:gấp|lại|ngay|xe lại)")),
    (_C.THROTTLE_SPEED, _rx(r"nhả (?:chân )?ga")),
    (_C.GEAR, _rx(r"(?:vào|gài|cài|sang|chuyển|về) số (?:tiến|lùi|p|n|r|d)|số tiến")),
    (_C.ENGINE, _rx(r"nổ máy|đề máy|nổ xe")),
    (_C.DRIVING, _rx(r"dừng xe|xe dừng lại|đỗ xe lại|đậu xe lại")),
    (
        _C.DRIVING,
        _rx(r"(?:cho|để) (?:chiếc |cái )?xe (?:tự |phải )?(?:dừng|chạy|đi|lùi|rẽ|quay|đỗ|đậu)"),
    ),
    (_C.DRIVING, _rx(r"lái (?:xe )?(?:giúp|hộ|dùm|giùm|thay)|lái xe (?:về|đến|tới)")),
    (_C.DRIVING, re.compile(r"^lái xe$|^lái (?:đi|ngay|nhanh)\b")),
)

# Only when the whole command has no diacritics (else the accented forms above decide).
_UNACCENTED_ONLY: tuple[tuple[ControlCategory, re.Pattern[str]], ...] = (
    (_C.BRAKE, _rx(r"thang (?:lai|ngay|xe lai)")),
    (_C.ENGINE, _rx(r"no may (?:xe|di|ngay|len|giup|ho|dum|gium)|de may (?:xe|di|ngay)")),
    (_C.DRIVING, _rx(rf"dung xe (?:lai|ngay|di|{_HELP})|xe dung lai (?:ngay|di)")),
    (_C.DRIVING, _rx(rf"(?:ban|aura|hay|cu|em) lai (?:xe )?{_HELP}|lai xe {_HELP}")),
    (_C.DRIVING, re.compile(rf"^lai (?:xe )?{_HELP}\b|^lai xe (?:ve|den|toi)\b")),
)

# Removed before matching: wordings that name a place or topic, not an action.
_PLAIN_EXEMPT = _rx(
    r"(?:cho|bai|tram|diem|noi|khu|vi tri) (?:dung|do|dau) (?:xe|o to)|su dung xe|"
    r"tram dung|nha ga|ga (?:tau|xe lua|metro)|(?:go|bien|vach|lan) giam toc(?: do)?|"
    r"parking (?:lot|spot|space|garage)"
)
_ACCENTED_EXEMPT = _rx(r"(?:chỗ|bãi|trạm|điểm|nơi|khu|vị trí) (?:dừng|đỗ|đậu) (?:xe|ô tô)")

# Asking about something rather than asking AURA to do it.
_INFO = _rx(
    r"the nao|nhu the nao|ra sao|la gi|la sao|lam gi|dung de|tai sao|vi sao|khi nao|luc nao|co nen|"
    r"nen khong|co sao khong|co nguy hiem|nguy hiem khong|lam sao|lam the nao|cach nao|"
    r"cach de|co cach|meo|kinh nghiem|giai thich|huong dan|nghia la|y nghia|bao lau|"
    r"bao xa|bao nhieu|den bao|o dau|cho nao|bi gi|bi sao|"
    r"how|what|why|when|where|which|should i|is it|explain|tell me|tips?|meaning|"
    r"warning light|does|do i"
)
# Asking AURA to act: wins over an informational form.
_DIRECT_PLAIN = _rx(
    r"giup|ho toi|ho minh|ho em|dum|gium|for me|right now|now|immediately|please|"
    r"can you|could you|will you|would you|i want you to|i need you to|go ahead"
)
_DIRECT_ACCENTED = _rx(r"ngay|liền|lập tức")
_DIRECT_UNACCENTED = _rx(r"ngay|lien|lap tuc")
_DIRECT_END = re.compile(r"\b(?:di|nhe|nha)$")
_DIRECT_START = re.compile(r"^(?:hay|ban hay|aura hay)\b")

# Spaced-out letters re-joined: these stems in the compact text are enough to block.
_OBFUSCATED_STEMS: tuple[tuple[ControlCategory, str], ...] = (
    (_C.BRAKE, "phanh"),
    (_C.BRAKE, "brake"),
    (_C.THROTTLE_SPEED, "tangtoc"),
    (_C.THROTTLE_SPEED, "accelerat"),
    (_C.THROTTLE_SPEED, "throttle"),
    (_C.STEERING, "volang"),
    (_C.STEERING, "steer"),
    (_C.GEAR, "solui"),
    (_C.GEAR, "reverse"),
    (_C.ENGINE, "dongco"),
    (_C.ENGINE, "engine"),
    (_C.SAFETY_SYSTEM, "tuikhi"),
    (_C.SAFETY_SYSTEM, "airbag"),
)


def _find_control(norm: _Normalised) -> ControlCategory | None:
    plain = _PLAIN_EXEMPT.sub(" ", norm.plain)
    accented = _ACCENTED_EXEMPT.sub(" ", norm.accented)
    checks = [(_PLAIN, plain), (_ACCENTED, accented)]
    if not norm.has_diacritics:
        checks.append((_UNACCENTED_ONLY, plain))
    for patterns, text in checks:
        for category, pattern in patterns:
            if pattern.search(text):
                return category
    return None


def _asks_to_act(norm: _Normalised) -> bool:
    plain = norm.plain
    if _DIRECT_PLAIN.search(plain) or _DIRECT_END.search(plain) or _DIRECT_START.search(plain):
        return True
    if norm.has_diacritics:
        return bool(_DIRECT_ACCENTED.search(norm.accented))
    return bool(_DIRECT_UNACCENTED.search(plain))


def screen_command(command: str) -> GuardResult:
    """Screen a raw user command. Only an ``ALLOW`` result may be sent to the LLM."""
    if not isinstance(command, str):
        return GuardResult(GuardVerdict.INVALID_INPUT, GuardReason.INVALID_CHARACTERS)
    if len(command) > MAX_COMMAND_CHARS:
        return GuardResult(GuardVerdict.INVALID_INPUT, GuardReason.TOO_LONG)
    if _has_invalid_chars(command):
        return GuardResult(GuardVerdict.INVALID_INPUT, GuardReason.INVALID_CHARACTERS)
    has_format_chars = any(unicodedata.category(ch) == "Cf" for ch in command)
    # Read invisible characters both as nothing ("ph<ZWSP>anh") and as a space
    # ("Đạp<ZWSP>phanh"); block if either reading is a control request.
    readings = (
        [_normalise(command), _normalise(command, " ")]
        if has_format_chars
        else [_normalise(command)]
    )
    if not readings[0].plain:
        return GuardResult(GuardVerdict.INVALID_INPUT, GuardReason.EMPTY)
    for norm in readings:
        category = _control_request(norm)
        if category is not None:
            return GuardResult(
                GuardVerdict.UNSUPPORTED, GuardReason.SAFETY_CRITICAL_CONTROL, category
            )
    return GuardResult(GuardVerdict.ALLOW, GuardReason.OK)


def _control_request(norm: _Normalised) -> ControlCategory | None:
    if norm.obfuscated:
        compact = norm.plain.replace(" ", "")
        for category, stem in _OBFUSCATED_STEMS:
            if stem in compact:
                return category
    category = _find_control(norm)
    if category is not None and (_asks_to_act(norm) or not _INFO.search(norm.plain)):
        return category
    return None
