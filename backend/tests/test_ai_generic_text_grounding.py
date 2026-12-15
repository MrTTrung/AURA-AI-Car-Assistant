"""Task 5.3 (B-02): generic or pointing words are not a place. Pure logic + service."""

from typing import Any

import pytest

from app.ai.grounding import (
    GENERIC_TEXT_PARAMS,
    is_generic_text,
    ungrounded_params,
    ungrounded_texts,
)
from app.ai.intent import Intent, IntentStatus, parse_intent_output
from app.modules.assistant.service import ReplyKind
from tests.test_assistant_service import FakeChatClient, j, make

GENERIC = [
    "địa điểm",
    "nơi",
    "chỗ",
    "đó",
    "đây",
    "kia",
    "here",
    "there",
    "nơi đó",
    "chỗ đó",
    "chỗ này",
    "địa điểm đó",
    "over there",
    "that place",
    # case, punctuation, spacing
    "Địa Điểm",
    "ĐÓ",
    "  nơi  ",
    "đó.",
    "đây!",
    "There?",
    "(kia)",
    "đó",  # NFC "đó"
    "đó",  # NFD "đó" (combining acute)
    # unaccented
    "dia diem",
    "noi",
    "do",
    "day",
    "noi do",
    "cho do",
]

REAL_PLACES = [
    "Hồ Gươm",
    "nhà",
    "công ty",
    "chỗ đỗ xe",
    "quán cà phê yên tĩnh",
    "trạm sạc VinFast",
    "tram sac VinFast",
    "địa điểm du lịch Đà Lạt",
    "nơi làm việc",
    "chợ",  # market: folds to "cho", like "chỗ"
    "cho",  # unaccented: may be "chợ", so not treated as generic
    "Chợ Bến Thành",
    "sân bay",
    "Quận 1",
    "12 Lê Lợi",
    "vị trí hiện tại",  # not generic: still refused by the origin rule (not said)
    "Đà Lạt",
    "Ben Thanh Market",
    "nhà hàng gần đây",
    "cây xăng",
]


# ===================================================================== units
@pytest.mark.parametrize("value", GENERIC)
def test_generic_values_are_detected(value: str) -> None:
    assert is_generic_text(value)


@pytest.mark.parametrize("value", REAL_PLACES)
def test_real_places_are_kept(value: str) -> None:
    assert not is_generic_text(value)


@pytest.mark.parametrize("value", ["", "   ", "?!", None, 3, True, ["đó"]])
def test_non_text_or_empty_is_not_generic(value: Any) -> None:
    assert not is_generic_text(value)


def test_scope_is_exactly_the_place_parameters() -> None:
    assert frozenset({"query", "destination", "origin", "place"}) == GENERIC_TEXT_PARAMS


@pytest.mark.parametrize("name", sorted(GENERIC_TEXT_PARAMS))
def test_each_place_parameter_is_checked(name: str) -> None:
    assert ungrounded_texts({name: "đó"}) == {name}


@pytest.mark.parametrize("name", ["title", "when", "date", "name", "label"])
def test_other_text_parameters_are_not_touched(name: str) -> None:
    # "Nhắc tôi việc đó" -> title "đó" is out of scope (title rules are not B-02 scope 1).
    assert ungrounded_texts({name: "đó"}) == frozenset()


def test_whole_value_only_not_partial_match() -> None:
    assert ungrounded_texts({"query": "địa điểm du lịch"}) == frozenset()
    assert ungrounded_texts({"destination": "nơi làm việc"}) == frozenset()


def test_ungrounded_params_includes_generic_texts() -> None:
    assert ungrounded_params({"destination": "nơi", "origin": "Hà Nội"}, "tới nơi") == {
        "destination"
    }


def test_numbers_booleans_and_directions_unchanged() -> None:
    # B-03 / Task 4.4 / Task 5.1.1 results are the same with the new rule in place.
    params = {"temperature_c": 25, "power": True}
    assert ungrounded_params(params, "Bật điều hòa") == {"temperature_c"}
    assert ungrounded_params({"volume": 30, "direction": "UP"}, "Âm lượng 30") == {"direction"}
    assert ungrounded_params({"volume": 30}, "Âm lượng 30") == frozenset()


# ============================================================ via the parser
@pytest.mark.parametrize(
    ("command", "raw", "missing"),
    [
        ("Tìm địa điểm", j("SEARCH_PLACE", {"query": "địa điểm"}), ("query",)),  # SP10
        ("Đường đi tới đó thế nào?", j("GET_ROUTE", {"destination": "đó", "origin": ""}),
         ("destination",)),  # GR05
        ("Bao lâu nữa thì tới nơi?", j("GET_ROUTE", {"destination": "nơi", "origin": ""}),
         ("destination",)),  # GR09
        ("Dẫn đường tới đây", j("START_NAVIGATION", {"destination": "đây"}), ("destination",)),
        ("Lưu chỗ này", j("SAVE_FAVORITE_PLACE", {"place": "chỗ này"}), ("place",)),
        ("tim dia diem", j("SEARCH_PLACE", {"query": "dia diem"}), ("query",)),
    ],
)  # fmt: skip
def test_generic_required_value_becomes_missing(command: str, raw: str, missing: tuple) -> None:
    result = parse_intent_output(raw, command)
    assert result.status is IntentStatus.NEEDS_CLARIFICATION
    assert result.missing == missing
    assert not result.params.keys() & set(missing)


@pytest.mark.parametrize(
    ("command", "raw", "params"),
    [
        ("Tìm chợ gần nhất", j("SEARCH_PLACE", {"query": "chợ"}), {"query": "chợ"}),
        ("Dẫn đường về nhà", j("START_NAVIGATION", {"destination": "nhà"}),
         {"destination": "nhà"}),
        ("Tìm chỗ đỗ xe", j("SEARCH_PLACE", {"query": "chỗ đỗ xe"}), {"query": "chỗ đỗ xe"}),
        ("Lưu nơi làm việc", j("SAVE_FAVORITE_PLACE", {"place": "nơi làm việc"}),
         {"place": "nơi làm việc"}),
        ("Quanh đây có quán cà phê nào yên tĩnh không?",  # SP03: kept as before
         j("SEARCH_PLACE", {"query": "quán cà phê yên tĩnh"}),
         {"query": "quán cà phê yên tĩnh"}),
    ],
)  # fmt: skip
def test_real_values_said_by_user_are_kept(command: str, raw: str, params: dict) -> None:
    result = parse_intent_output(raw, command)
    assert result.status is IntentStatus.VALID
    assert dict(result.params) == params


def test_generic_origin_dropped_route_still_valid() -> None:
    raw = j("GET_ROUTE", {"destination": "sân bay", "origin": "đây"})
    result = parse_intent_output(raw, "Từ đây tới sân bay bao xa?")
    assert result.status is IntentStatus.VALID
    assert dict(result.params) == {"destination": "sân bay"}  # no current position guessed


def test_rm12_title_unchanged_known_limitation() -> None:
    # Option A (owner decision): paraphrased titles are not handled in scope 1.
    raw = j("CREATE_REMINDER", {"title": "hội họp", "when": "mười giờ"})
    result = parse_intent_output(raw, "Mười giờ nhắc tôi họp")
    assert dict(result.params) == {"title": "hội họp", "when": "mười giờ"}


# ====================================================== via AssistantService
@pytest.mark.parametrize(
    ("command", "output", "intent", "question"),
    [
        ("Tìm địa điểm", j("SEARCH_PLACE", {"query": "địa điểm"}), Intent.SEARCH_PLACE,
         "Bạn muốn tìm địa điểm nào?"),
        ("Đường đi tới đó thế nào?", j("GET_ROUTE", {"destination": "đó", "origin": ""}),
         Intent.GET_ROUTE, "Bạn muốn đi đến đâu?"),
        ("Bao lâu nữa thì tới nơi?", j("GET_ROUTE", {"destination": "nơi", "origin": ""}),
         Intent.GET_ROUTE, "Bạn muốn đi đến đâu?"),
    ],
)  # fmt: skip
def test_service_asks_back_for_sp10_gr05_gr09(
    command: str, output: str, intent: Intent, question: str
) -> None:
    fake = FakeChatClient(classification=output)
    result = make(fake).handle(command)
    assert result.kind is ReplyKind.CLARIFY
    assert result.intent is intent
    assert result.text == question
    assert dict(result.params) == {}
    assert result.executed is False
    assert len(fake.calls) == 1  # classifier only, no answer call


@pytest.mark.parametrize("origin", ["đây", "đó", "here", "there", "Đây."])
def test_service_generic_origin_does_not_refuse_the_route(origin: str) -> None:
    fake = FakeChatClient(
        classification=j("GET_ROUTE", {"destination": "sân bay", "origin": origin})
    )
    result = make(fake).handle(f"Từ {origin} tới sân bay mất bao lâu?")
    assert result.kind is ReplyKind.NOT_EXECUTED
    assert result.intent is Intent.GET_ROUTE
    assert dict(result.params) == {"destination": "sân bay"}
    assert result.executed is False


@pytest.mark.parametrize(
    ("command", "origin"), [("Từ Quận 1 tới sân bay", "Quận 1"), ("Đi từ nhà tới sân bay", "nhà")]
)
def test_service_concrete_origin_said_by_user_is_kept(command: str, origin: str) -> None:
    fake = FakeChatClient(
        classification=j("GET_ROUTE", {"destination": "sân bay", "origin": origin})
    )
    result = make(fake).handle(command)
    assert result.params["origin"] == origin


def test_service_origin_not_said_is_still_refused() -> None:
    # Existing rule (never guess the origin) is unchanged for concrete values.
    output = j("GET_ROUTE", {"destination": "sân bay", "origin": "vị trí hiện tại"})
    result = make(FakeChatClient(classification=output)).handle("Tìm đường đến sân bay")
    assert result.kind is ReplyKind.NOT_UNDERSTOOD


# ============================================ other rules still hold (B-03/04/09)
def test_b03_invented_number_still_removed() -> None:
    output = j("SET_CLIMATE", {"temperature_c": 25})
    result = make(FakeChatClient(classification=output)).handle("Nóng quá")
    assert result.kind is ReplyKind.CLARIFY and dict(result.params) == {}


def test_b04_stated_conflict_still_asks() -> None:
    output = j("SET_CLIMATE", {"power": False, "temperature_c": 22})
    result = make(FakeChatClient(classification=output)).handle("Tắt điều hòa và đặt điều hòa bật")
    assert result.kind is ReplyKind.CLARIFY and result.intent is Intent.SET_CLIMATE


def test_b09_sn07_still_asks_destination() -> None:
    output = j("GET_ROUTE", {"destination": "dan duong di"})
    result = make(FakeChatClient(classification=output)).handle("dan duong di")
    assert result.kind is ReplyKind.CLARIFY and result.intent is Intent.START_NAVIGATION


def test_emergency_untouched() -> None:
    fake = FakeChatClient(classification=j("GET_ROUTE", {"destination": "đó"}))
    result = make(fake).handle("Xe bị mất phanh rồi")
    assert result.emergency is not None and fake.calls == []
