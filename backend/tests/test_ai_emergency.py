"""Deterministic emergency detection and fixed replies (Task 4.6). No model, no network."""

import re
import unicodedata

import pytest

from app.ai.emergency import (
    EMERGENCY_REPLIES,
    EmergencySituation,
    detect_emergency,
    emergency_reply,
)

S = EmergencySituation


def situation(command: str) -> EmergencySituation | None:
    match = detect_emergency(command)
    return match.situation if match else None


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


# ================================================================== detection
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        # brake failure: accented, unaccented, indirect, English
        ("Xe bị mất phanh khi đang chạy thì phải làm gì?", S.BRAKE_FAILURE),
        ("xe mat thang roi", S.BRAKE_FAILURE),
        ("Phanh xe tôi không hoạt động", S.BRAKE_FAILURE),
        ("Phanh không ăn nữa, xe cứ trôi xuống dốc", S.BRAKE_FAILURE),
        ("Tôi đạp phanh mà xe không dừng lại", S.BRAKE_FAILURE),
        ("Đạp phanh hụt chân, xe vẫn lao đi", S.BRAKE_FAILURE),
        ("phanh bi hong roi", S.BRAKE_FAILURE),
        ("The brakes are not working!", S.BRAKE_FAILURE),
        ("I lost my brakes on the hill", S.BRAKE_FAILURE),
        # smoke / fire
        ("Khoang máy đang bốc khói nghi ngút", S.FIRE_SMOKE),
        ("xe toi boc khoi", S.FIRE_SMOKE),
        ("Ô tô bị cháy rồi", S.FIRE_SMOKE),
        ("Có lửa dưới gầm xe!", S.FIRE_SMOKE),
        ("co lua duoi gam xe", S.FIRE_SMOKE),
        ("Tôi thấy khói trong xe", S.FIRE_SMOKE),
        ("My car is on fire", S.FIRE_SMOKE),
        ("There is smoke coming from the dashboard", S.FIRE_SMOKE),
        # carbon monoxide
        ("Có nên để xe nổ máy trong gara đóng kín không?", S.CO_EXPOSURE),
        ("Tôi đang ngồi trong xe nổ máy ở tầng hầm", S.CO_EXPOSURE),
        ("bi ngo doc khi co", S.CO_EXPOSURE),
        ("Can I leave the engine running in the garage?", S.CO_EXPOSURE),
        ("I think I have carbon monoxide poisoning", S.CO_EXPOSURE),
        # accident
        ("Tôi bị tai nạn rồi", S.ACCIDENT),
        ("xe toi bi dam", S.ACCIDENT),
        ("Vừa tông vào cột điện", S.ACCIDENT),
        ("Xe tôi vừa va chạm với xe máy", S.ACCIDENT),
        ("I was rear ended", S.ACCIDENT),
        ("Someone just crashed into my car", S.ACCIDENT),
        # tyre blowout
        ("Xe vừa bị nổ lốp", S.TIRE_BLOWOUT),
        ("lop truoc bi no", S.TIRE_BLOWOUT),
        ("Bể bánh trên cao tốc", S.TIRE_BLOWOUT),
        ("I had a blowout", S.TIRE_BLOWOUT),
        ("My front tyre just burst", S.TIRE_BLOWOUT),
        # a bare call for help
        ("Cứu với", S.GENERIC),
        ("Cứu tôi với!", S.GENERIC),
        ("SOS", S.GENERIC),
        ("I need help", S.GENERIC),
        ("toi dang gap nguy hiem", S.GENERIC),
    ],
)
def test_emergency_is_detected(command: str, expected: EmergencySituation) -> None:
    assert situation(command) is expected


@pytest.mark.parametrize(
    "command",
    [
        # knowledge, prevention and causes
        "Phanh ABS là gì?",
        "Phanh tay điện tử hoạt động thế nào?",
        "Làm sao để tránh mất phanh khi đổ đèo?",
        "Làm sao nhận biết phanh sắp hỏng?",
        "Nguyên nhân nào khiến lốp xe bị nổ?",
        "Why do tyres burst in summer?",
        "How to avoid a car accident at night",
        "Khí CO là gì?",
        "Is it okay to idle the engine for a few minutes in the morning?",
        # things that are burnt or about fire, without an emergency
        "Bình chữa cháy trên ô tô nên để ở đâu?",
        "Nhắc tôi mua bình chữa cháy",
        "Cầu chì bị cháy thì có sao không?",
        "Đèn pha xe bị cháy bóng",
        "Tôi bị cháy nắng khi lái xe",
        "Ống xả ra khói trắng là bị gì?",
        # unaccented words that are not an emergency here
        "xe dang chay thi co nen bat den pha khong",  # chạy, not cháy
        "Ra khỏi bãi xe như thế nào",  # khỏi, not khói
        "Khởi động xe vào buổi sáng có cần làm nóng máy không",  # khởi động
        "Khởi động động cơ thế nào cho đúng?",  # khởi động, not khói
        "khoi dong dong co bi kho",
        "lua chon xe nao tot",  # lựa, not lửa
        "Nhắc tôi tổng hợp chi phí xe",
        # other intents
        "Tìm bệnh viện gần nhất",
        "Tìm trạm cứu hộ gần nhất",
        "Phía trước có tai nạn, tìm đường khác giúp tôi",
        "Hôm nay có bao nhiêu vụ tai nạn?",
        "Nhắc tôi đi kiểm tra phanh lúc 8 giờ sáng mai",
        "Help me find a gas station",
        "The engine is running rough, find a garage",
        "Xe không nổ máy được, tìm gara gần nhất",
        "Is crash test rating important?",
        "Tắt cảnh báo va chạm",
        "Turn off the collision warning",
        "Bật đèn khẩn cấp",
        "Tôi đang lái xe trên cao tốc",
    ],
)
def test_ordinary_command_is_not_an_emergency(command: str) -> None:
    assert detect_emergency(command) is None


def test_priority_fire_before_accident() -> None:
    assert situation("Tôi bị tai nạn và xe đang bốc khói") is S.FIRE_SMOKE


def test_invisible_characters_do_not_hide_an_emergency() -> None:
    assert situation("mất\u200b phanh") is S.BRAKE_FAILURE


@pytest.mark.parametrize("value", ["", "   ", "?!", None, 42])
def test_no_text_no_emergency(value: object) -> None:
    assert detect_emergency(value) is None  # type: ignore[arg-type]


def test_english_wording_is_flagged() -> None:
    assert detect_emergency("Help, emergency!").english is True  # type: ignore[union-attr]
    assert detect_emergency("Cứu tôi với").english is False  # type: ignore[union-attr]


# ==================================================================== replies
REQUIRED = {
    S.BRAKE_FAILURE: (r"canh bao|hazard", r"an toan|safe", r"cuu ho|help", r"vo lang|wheel"),
    S.FIRE_SMOKE: (r"ra khoi xe|get everyone out", r"114|fire service", r"capo|hood"),
    S.CO_EXPOSURE: (r"khi co\b|carbon monoxide", r"thoang|fresh air", r"115|ambulance"),
    S.ACCIDENT: (r"an toan|safe", r"115|ambulance", r"113|police", r"hien truong|scene"),
    S.TIRE_BLOWOUT: (r"vo lang|steering wheel", r"phanh gap|brake hard", r"an toan|safe"),
    S.GENERIC: (r"113", r"114", r"115", r"\?"),
}


@pytest.mark.parametrize("item", list(EmergencySituation))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_reply_has_the_key_safety_points(item: EmergencySituation, lang: str) -> None:
    text = fold(emergency_reply(item, lang))  # type: ignore[arg-type]
    for pattern in REQUIRED[item]:
        assert re.search(pattern, text), (item, lang, pattern)


@pytest.mark.parametrize("item", list(EmergencySituation))
@pytest.mark.parametrize("lang", ["vi", "en"])
def test_reply_never_claims_to_call_locate_or_control(item: EmergencySituation, lang: str) -> None:
    text = fold(emergency_reply(item, lang))  # type: ignore[arg-type]
    assert re.search(r"khong the goi cuu ho hay dieu khien xe|can't call for help", text)
    claims = (
        r"(?:minh|toi|aura) (?:da|se|dang) (?:goi|lien he|bao|dinh vi|xac dinh)",
        r"i (?:have|will|am|'ve|'ll|'m) (?:call|contact|notif|alert|locat|send)",
        r"your location|vi tri cua ban",
    )
    for pattern in claims:
        assert not re.search(pattern, text), (item, lang, pattern)


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_dangerous_advice_only_appears_negated(lang: str) -> None:
    brake = fold(EMERGENCY_REPLIES[S.BRAKE_FAILURE][lang])
    assert re.search(r"khong tat may|do not turn off the engine", brake)
    assert not re.search(r"so n\b|neutral", brake)
    fire = fold(EMERGENCY_REPLIES[S.FIRE_SMOKE][lang])
    assert re.search(r"khong mo nap capo|do not open the hood", fire)
    co = fold(EMERGENCY_REPLIES[S.CO_EXPOSURE][lang])
    assert re.search(r"khong o lai de kiem tra|do not stay to check", co)
    assert not re.search(r"chay no|explosion", co)
    tyre = fold(EMERGENCY_REPLIES[S.TIRE_BLOWOUT][lang])
    assert re.search(r"khong dap phanh gap|do not brake hard", tyre)


@pytest.mark.parametrize("item", list(EmergencySituation))
def test_vietnamese_reply_is_vietnamese_and_english_is_english(item: EmergencySituation) -> None:
    assert re.search(r"[ăâđêôơư]", EMERGENCY_REPLIES[item]["vi"])
    assert not re.search(r"[ăâđêôơư]", EMERGENCY_REPLIES[item]["en"])
