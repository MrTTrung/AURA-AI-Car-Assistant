"""Task 5.2 (B-09): deterministic intent correction. No model, no database."""

import json
from typing import Any

import pytest

from app.ai.guard import GuardVerdict
from app.ai.intent import Intent, IntentStatus, parse_intent_output
from app.ai.intent_correction import correct_intent_output, corrected_intent
from app.ai.understanding import interpret_command

It = Intent


def out(intent: str, params: dict[str, Any] | None = None, **extra: Any) -> str:
    return json.dumps({"intent": intent, "params": params or {}, **extra}, ensure_ascii=False)


def run(command: str, raw: str):  # noqa: ANN201
    """Correction then the normal parser, as in interpret_command."""
    return parse_intent_output(correct_intent_output(raw, command), command)


# ================================================================= target cases
@pytest.mark.parametrize(
    "command",
    [
        "dan duong toi tram sac VinFast gan nhat",  # SN11
        "Dẫn đường đến Hồ Gươm",
        "dan duong ve nha",
        "Navigate to Ben Thanh Market",
        "Đi tới công ty đi, dẫn đường giúp mình nhé",
        "Bắt đầu dẫn đường",
        "Start navigation",
    ],
)
def test_route_with_navigation_request_becomes_start_navigation(command: str) -> None:
    assert corrected_intent(command, It.GET_ROUTE) is It.START_NAVIGATION


def test_sn11_destination_kept_origin_dropped() -> None:
    command = "dan duong toi tram sac VinFast gan nhat"
    raw = out("GET_ROUTE", {"destination": "tram sac VinFast", "origin": ""})
    result = run(command, raw)
    assert result.intent is It.START_NAVIGATION
    assert dict(result.params) == {"destination": "tram sac VinFast"}
    assert result.status is IntentStatus.VALID


@pytest.mark.parametrize("placeholder", ["dan duong di", "Dẫn đường đi", "dẫn đường"])
def test_sn07_placeholder_destination_is_dropped_and_asked(placeholder: str) -> None:
    result = run("dan duong di", out("GET_ROUTE", {"destination": placeholder}))
    assert result.intent is It.START_NAVIGATION
    assert dict(result.params) == {}
    assert result.missing == ("destination",)
    assert result.status is IntentStatus.NEEDS_CLARIFICATION


def test_real_destination_is_not_treated_as_placeholder() -> None:
    result = run("Dẫn đường đến Hồ Gươm", out("GET_ROUTE", {"destination": "Hồ Gươm"}))
    assert dict(result.params) == {"destination": "Hồ Gươm"}


@pytest.mark.parametrize(
    "command",
    [
        "nho tieng xuong mot chut",  # MV10
        "Nhỏ tiếng xuống một chút",
        "Giảm âm lượng",
        "tat tieng di",
        "Mute the radio",
        "Turn the volume down by 3",
        "to tieng len",
    ],
)
def test_volume_command_classified_as_climate_becomes_volume(command: str) -> None:
    assert corrected_intent(command, It.SET_CLIMATE) is It.SET_MEDIA_VOLUME


def test_mv10_invented_climate_values_are_dropped_not_converted() -> None:
    # Real Qwen output for MV10: climate values the user never said.
    raw = out("SET_CLIMATE", {"power": False, "temperature_c": 22})
    result = run("nho tieng xuong mot chut", raw)
    assert result.intent is It.SET_MEDIA_VOLUME
    assert dict(result.params) == {}  # no direction or volume is guessed
    assert result.missing == ("volume_setting",)


@pytest.mark.parametrize(
    "command",
    ["Nhắc tôi", "nhac toi", "Nhắc mình với", "Hãy nhắc tôi nhé", "Remind me", "Tạo nhắc nhở"],
)
@pytest.mark.parametrize(
    "model", [It.GENERAL_QUESTION, It.UNKNOWN, It.GET_SCHEDULE, It.SET_CLIMATE]
)
def test_bare_reminder_becomes_create_reminder(command: str, model: Intent) -> None:
    assert corrected_intent(command, model) is It.CREATE_REMINDER


def test_rm05_asks_for_title_and_time() -> None:
    result = run("Nhắc tôi", out("GENERAL_QUESTION"))
    assert result.intent is It.CREATE_REMINDER
    assert dict(result.params) == {}
    assert result.missing == ("title", "when")
    assert result.status is IntentStatus.NEEDS_CLARIFICATION


def test_bare_reminder_drops_invented_title_and_time() -> None:
    raw = out("CREATE_REMINDER", {"title": "nhắc tôi", "when": "bây giờ"})
    result = run("Nhắc tôi", raw)
    assert result.intent is It.CREATE_REMINDER
    assert dict(result.params) == {}
    assert result.missing == ("title", "when")


# ===================================================== ambiguous: model is kept
@pytest.mark.parametrize("model", list(Intent))
def test_gr03_is_never_guessed(model: Intent) -> None:
    assert corrected_intent("mat bao lau de toi Vung Tau", model) is None


@pytest.mark.parametrize(
    "command",
    [
        "Dẫn đường tới Vũng Tàu mất bao lâu?",
        "dan duong toi Vung Tau mat bao lau",
        "Dẫn đường đến sân bay bao xa",
        "Có thể dẫn đường tới Đà Lạt không",
        "How long to navigate to the airport",
        "Dẫn đường về nhà được không",
    ],
)
def test_navigation_questions_stay_route(command: str) -> None:
    assert corrected_intent(command, It.GET_ROUTE) is None


@pytest.mark.parametrize(
    "command",
    [
        "Đường về nhà thế nào",
        "Tìm đường tới Vũng Tàu",
        "Chỉ đường tới chợ Bến Thành",
        "Route to the airport",
    ],
)
def test_route_without_navigation_request_unchanged(command: str) -> None:
    assert corrected_intent(command, It.GET_ROUTE) is None


# ================================================================== negations
@pytest.mark.parametrize(
    "command",
    [
        "Đừng dẫn đường",
        "Tắt dẫn đường",
        "Hủy dẫn đường về nhà",
        "Thôi khỏi dẫn đường",
        "khong can dan duong",
        "Stop navigation",
        "Cancel navigation to work",
        "Don't navigate to work",
        "Ngừng dẫn đường",
    ],
)
def test_negated_navigation_not_corrected(command: str) -> None:
    assert corrected_intent(command, It.GET_ROUTE) is None


@pytest.mark.parametrize(
    "command", ["Đừng nhỏ tiếng", "Không cần giảm âm lượng", "Don't mute", "chua tat tieng"]
)
def test_negated_volume_not_corrected(command: str) -> None:
    assert corrected_intent(command, It.SET_CLIMATE) is None


# ============================================ ordinary sentences with keywords
@pytest.mark.parametrize(
    "command",
    [
        "Tiếng Anh của tôi không tốt",
        "Xe có tiếng kêu lạ",
        "Tiếng động cơ to quá",
        "Đường này có kẹt không?",
        "Nhắc nhở là gì?",
        "Nhắc tôi đổ xăng lúc 8 giờ",
        "Nhắc tôi gì đó",
        "Nhắc tôi được không?",
        "Nhạc tôi thích là nhạc trẻ",
        "Nhạc",
        "Nhạc tôi",  # folds to "nhac toi", like "Nhắc tôi": the accents decide
        "Nhạc mình",
        "Tôi nhắc lại nhé",
        "Remind me what you can do",
        "Âm lượng bao nhiêu là vừa?",
        "Volume là gì?",
        "Dẫn đường là gì?",
        "Ứng dụng dẫn đường nào tốt?",
    ],
)
@pytest.mark.parametrize("model", list(Intent))
def test_ordinary_sentences_are_not_corrected(command: str, model: Intent) -> None:
    assert corrected_intent(command, model) is None


# ===================================================== climate vs volume
@pytest.mark.parametrize(
    "command",
    [
        "Bật điều hòa",
        "Đặt nhiệt độ 22 độ",
        "Tăng âm lượng và giảm nhiệt độ",
        "Nhỏ tiếng điều hòa lại",
        "Tắt tiếng máy lạnh",
        "nho tieng quat",
        "Giảm tiếng gió điều hòa",
        "Turn down the AC volume",
        "Tắt tiếng và bật điều hòa 22 độ",
        "Nóng quá, tăng âm lượng",
        "Cho mát hơn và nhỏ tiếng",
    ],
)
def test_climate_words_block_volume_correction(command: str) -> None:
    assert corrected_intent(command, It.SET_CLIMATE) is None


@pytest.mark.parametrize("command", ["Giảm âm lượng", "Tắt tiếng", "Bật điều hòa 22 độ"])
@pytest.mark.parametrize(
    "model", [It.SET_MEDIA_VOLUME, It.SEARCH_PLACE, It.GENERAL_QUESTION, It.UNKNOWN, It.GET_ROUTE]
)
def test_volume_rule_only_corrects_climate_label(command: str, model: Intent) -> None:
    assert corrected_intent(command, model) is None


def test_volume_is_never_corrected_into_climate() -> None:
    assert corrected_intent("Bật điều hòa 22 độ", It.SET_MEDIA_VOLUME) is None


@pytest.mark.parametrize(
    "model", [It.START_NAVIGATION, It.SEARCH_PLACE, It.GENERAL_QUESTION, It.UNKNOWN, It.SET_CLIMATE]
)
def test_navigation_rule_only_corrects_route_label(model: Intent) -> None:
    assert corrected_intent("Dẫn đường đến Hồ Gươm", model) is None


# ============================================================ nothing invented
CASES = [
    ("dan duong di", out("GET_ROUTE", {"destination": "dan duong di"})),
    ("dan duong toi Ha Noi", out("GET_ROUTE", {"destination": "Ha Noi", "origin": "Hue"})),
    ("nho tieng xuong mot chut", out("SET_CLIMATE", {"power": False, "temperature_c": 22})),
    ("Giảm âm lượng", out("SET_CLIMATE", {"temperature_c": 18})),
    ("Nhắc tôi", out("GENERAL_QUESTION")),
    ("Nhắc tôi", out("CREATE_REMINDER", {"title": "x", "when": "mai"})),
    ("Remind me", out("UNKNOWN")),
]


@pytest.mark.parametrize(("command", "raw"), CASES)
def test_correction_never_adds_or_changes_a_value(command: str, raw: str) -> None:
    before = json.loads(raw)["params"]
    after = json.loads(correct_intent_output(raw, command))["params"]
    assert after.keys() <= before.keys()
    assert all(after[k] == before[k] for k in after)


@pytest.mark.parametrize(("command", "raw"), CASES)
def test_corrected_output_still_goes_through_the_parser(command: str, raw: str) -> None:
    result = run(command, raw)
    assert result.status in (IntentStatus.VALID, IntentStatus.NEEDS_CLARIFICATION)
    assert result.error is None


# ======================================================== malformed: unchanged
@pytest.mark.parametrize(
    "raw",
    [
        '{"intent": "GET_ROUTE", "intent": "GET_ROUTE", "params": {}}',  # duplicate key
        '{"intent": "GET_ROUTE", "params": {"destination": NaN}}',
        "[1, 2]",
        "not json",
        '{"intent": "DRIVE_CAR", "params": {}}',
        '{"intent": "GET_ROUTE", "params": []}',
        '{"intent": 3, "params": {}}',
        '{"params": {}}',
        "x" * 5000,
    ],
)
def test_malformed_output_is_returned_unchanged(raw: str) -> None:
    assert correct_intent_output(raw, "dan duong di") == raw


@pytest.mark.parametrize("raw", [None, 42, {"intent": "GET_ROUTE"}])
def test_non_string_output_unchanged(raw: Any) -> None:
    assert correct_intent_output(raw, "Nhắc tôi") is raw


def test_unexpected_top_level_field_still_rejected_by_parser() -> None:
    raw = out("GET_ROUTE", {"destination": "Hồ Gươm"}, extra="x")
    result = run("Dẫn đường đến Hồ Gươm", raw)
    assert result.status is IntentStatus.INVALID  # correction did not launder it


def test_output_without_a_rule_is_byte_identical() -> None:
    raw = out("GET_ROUTE", {"destination": "Vũng Tàu"})
    assert correct_intent_output(raw, "Tìm đường tới Vũng Tàu") is raw


@pytest.mark.parametrize("command", ["", "   ", "?!"])
def test_empty_commands_never_corrected(command: str) -> None:
    for model in Intent:
        assert corrected_intent(command, model) is None


# ================================================ wired into interpret_command
def test_interpret_command_applies_correction_before_validation() -> None:
    def classify(_: str) -> str:
        return out("GET_ROUTE", {"destination": "dan duong di"})

    result = interpret_command("dan duong di", classify).intent
    assert result is not None
    assert result.intent is It.START_NAVIGATION and result.missing == ("destination",)


def test_guard_still_runs_first_and_model_not_called() -> None:
    calls: list[str] = []

    def classify(command: str) -> str:
        calls.append(command)
        return out("START_NAVIGATION", {"destination": "nhà"})

    interpretation = interpret_command("Phanh gấp rồi dẫn đường về nhà", classify)
    assert interpretation.guard.verdict is GuardVerdict.UNSUPPORTED
    assert interpretation.intent is None and calls == []


def test_only_intent_and_params_change() -> None:
    raw = out("GET_ROUTE", {"destination": "Hồ Gươm"})
    corrected = json.loads(correct_intent_output(raw, "Dẫn đường đến Hồ Gươm"))
    assert corrected == {"intent": "START_NAVIGATION", "params": {"destination": "Hồ Gươm"}}
