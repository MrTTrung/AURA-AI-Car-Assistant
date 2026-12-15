"""Numeric grounding (Task 4.3, B-03). Pure logic: no LLM, no database."""

from typing import Any

import pytest

from app.ai.grounding import (
    BOOLEAN_PARAMS,
    CHOICE_PARAMS,
    NUMERIC_PARAM_KIND,
    boolean_evidence,
    direction_evidence,
    numbers_in_command,
    stated_conflicts,
    ungrounded_booleans,
    ungrounded_choices,
    ungrounded_numbers,
    ungrounded_params,
)
from app.ai.intent import (
    INTENT_SPECS,
    BoolParam,
    ChoiceParam,
    Intent,
    IntentStatus,
    numeric_params,
    parse_intent_output,
    without_params,
)


def test_every_numeric_parameter_has_a_kind() -> None:
    every = frozenset().union(*(numeric_params(intent) for intent in Intent))
    assert every == {"temperature_c", "volume", "step"}
    assert set(NUMERIC_PARAM_KIND) == every


# ---------------------------------------------------------------- reading numbers
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("Đặt nhiệt độ 22 độ", [(22.0, {"temperature"})]),
        ("Chỉnh nhiệt độ điều hòa xuống 20.5 độ", [(20.5, {"temperature"})]),
        ("Đặt nhiệt độ 22,5 độ", [(22.5, {"temperature"})]),
        ("22°C nhé", [(22.0, {"temperature"})]),
        ("Set the AC to 23 degrees", [(23.0, {"temperature"})]),
        ("Tăng âm lượng lên 50", [(50.0, {"volume"})]),
        ("Giảm âm lượng 5 nấc", [(5.0, {"volume"})]),
        ("Turn the volume down by 3", [(3.0, {"volume"})]),
        ("Nhiệt độ 22 độ, âm lượng 50", [(22.0, {"temperature"}), (50.0, {"volume"})]),
        ("âm lượng 30 và nhiệt độ 24", [(30.0, {"volume"}), (24.0, {"temperature"})]),
        ("Nhắc tôi lúc 8 giờ, âm lượng 20", [(8.0, set()), (20.0, {"volume"})]),
        ("Đặt -5 độ", [(-5.0, {"temperature"})]),
        ("Mức 22", [(22.0, {"temperature", "volume"})]),  # no hint: either kind
        ("Nóng quá", []),
        ("nho tieng xuong mot chut", []),  # "một chút" is "a little", not 1
        ("Đặt hai mươi hai độ", []),  # number words are not read
        ("22.3.4 độ", []),
    ],
)
def test_numbers_in_command(command: str, expected: list[tuple[float, set[str]]]) -> None:
    assert [(n, set(k)) for n, k in numbers_in_command(command)] == expected


# --------------------------------------------------------------- grounding check
@pytest.mark.parametrize(
    ("params", "command"),
    [
        ({"temperature_c": 22.0}, "Đặt nhiệt độ 22 độ"),
        ({"temperature_c": 22.0, "power": True}, "Bật điều hòa 22 độ"),
        ({"temperature_c": 20.5}, "Chỉnh nhiệt độ xuống 20.5 độ"),
        ({"temperature_c": 22.5}, "Nhiệt độ 22,5 độ"),
        ({"volume": 50}, "Tăng âm lượng lên 50"),
        ({"direction": "UP", "step": 5}, "Tăng âm lượng thêm 5"),
        ({"volume": 50}, "Nhiệt độ 22 độ, âm lượng 50"),
        ({"temperature_c": 22.0}, "Nhiệt độ 22 độ, âm lượng 50"),
        ({"volume": 30}, "Mức 30"),
        ({"muted": True}, "Tắt tiếng"),  # booleans are not numbers
        ({"query": "Landmark 81"}, "Tìm Landmark 81"),  # text is not checked here
    ],
)
def test_number_said_by_user_is_grounded(params: dict[str, Any], command: str) -> None:
    assert ungrounded_numbers(params, command) == frozenset()


@pytest.mark.parametrize(
    ("params", "command", "bad"),
    [
        ({"temperature_c": 25.0}, "Nóng quá", {"temperature_c"}),  # invented
        ({"temperature_c": 25.0, "power": True}, "Nóng quá, cho mát hơn chút", {"temperature_c"}),
        ({"volume": 50}, "Tăng âm lượng", {"volume"}),
        ({"direction": "UP", "step": 1}, "Tăng âm lượng", {"step"}),
        ({"direction": "DOWN", "step": 1}, "nho tieng xuong mot chut", {"step"}),
        ({"temperature_c": 30.0}, "Đặt nhiệt độ 40 độ", {"temperature_c"}),  # clamped
        ({"temperature_c": 22.0}, "Đặt nhiệt độ 22.5 độ", {"temperature_c"}),  # rounded
        ({"temperature_c": 22.5}, "Đặt nhiệt độ 22 độ", {"temperature_c"}),
        ({"temperature_c": 5.0}, "Đặt -5 độ", {"temperature_c"}),  # sign dropped
        # The number belongs to the other setting: not mixed up.
        ({"temperature_c": 50.0}, "Nhiệt độ 22 độ, âm lượng 50", {"temperature_c"}),
        ({"volume": 22}, "Nhiệt độ 22 độ, âm lượng 50", {"volume"}),
        ({"volume": 24}, "Bật điều hòa 24 độ", {"volume"}),
        ({"temperature_c": 30.0}, "Âm lượng 30", {"temperature_c"}),
        # A time or a distance is not a setting.
        ({"volume": 8}, "Nhắc tôi lúc 8 giờ", {"volume"}),
        ({"step": 5}, "Còn 5 km nữa", {"step"}),
        # Several parameters at once: each is checked.
        ({"direction": "UP", "step": 3}, "Tăng âm lượng 5 nấc", {"step"}),
        ({"temperature_c": 22.0, "volume": 30}, "Nóng quá", {"temperature_c", "volume"}),
        # A number-valued parameter with no known kind is never trusted.
        ({"speed": 50}, "Chạy 50", {"speed"}),
    ],
)
def test_number_not_said_by_user_is_ungrounded(
    params: dict[str, Any], command: str, bad: set[str]
) -> None:
    assert ungrounded_numbers(params, command) == bad


# ---------------------------------------------------------- removing a parameter
def test_without_params_makes_required_setting_missing() -> None:
    result = parse_intent_output('{"intent": "SET_CLIMATE", "params": {"temperature_c": 25}}')
    assert result.status is IntentStatus.VALID
    cleaned = without_params(result, frozenset({"temperature_c"}))
    assert cleaned.intent is Intent.SET_CLIMATE
    assert cleaned.status is IntentStatus.NEEDS_CLARIFICATION
    assert cleaned.missing == ("climate_setting",)
    assert dict(cleaned.params) == {}


def test_without_params_keeps_other_grounded_parameters() -> None:
    raw = '{"intent": "SET_MEDIA_VOLUME", "params": {"direction": "DOWN", "step": 1}}'
    cleaned = without_params(parse_intent_output(raw), frozenset({"step"}))
    assert cleaned.status is IntentStatus.VALID
    assert dict(cleaned.params) == {"direction": "DOWN"}
    with pytest.raises(TypeError):
        cleaned.params["step"] = 1  # type: ignore[index]


def test_without_params_leaves_invalid_and_untouched_results_alone() -> None:
    invalid = parse_intent_output('{"intent": "SET_CLIMATE", "params": {"temperature_c": 40}}')
    assert without_params(invalid, frozenset({"temperature_c"})) is invalid
    valid = parse_intent_output('{"intent": "SET_MEDIA_VOLUME", "params": {"volume": 30}}')
    assert without_params(valid, frozenset()) is valid
    assert without_params(valid, frozenset({"temperature_c"})) is valid


# ================================================== booleans (Task 4.4, B-03 part 2)
def test_boolean_parameters_are_exactly_power_and_muted() -> None:
    every = {
        name
        for spec in INTENT_SPECS.values()
        for name, param in spec.params.items()
        if isinstance(param, BoolParam)
    }
    assert every == set(BOOLEAN_PARAMS) == {"power", "muted"}


@pytest.mark.parametrize(
    ("command", "power", "muted"),
    [
        # Stated on/off: accented, unaccented, English.
        ("Bật điều hòa", {True}, set()),
        ("Tắt điều hòa giúp tôi", {False}, set()),
        ("bat may lanh", {True}, set()),
        ("tat dieu hoa di", {False}, set()),
        ("Mở máy lạnh 24 độ giúp mình", {True}, set()),
        ("Turn on the air conditioner", {True}, set()),
        ("Turn the AC off", {False}, set()),
        ("Tắt tiếng", set(), {True}),
        ("tat tieng di", set(), {True}),
        ("Tắt âm thanh", set(), {True}),
        ("Mute the radio", set(), {True}),
        ("Bật lại tiếng", set(), {False}),
        ("mo tieng lai", set(), {False}),
        ("Unmute", set(), {False}),
        ("Bỏ tắt tiếng", set(), {False}),  # "undo mute" = unmute
        ("bo tat tieng", set(), {False}),
        # Several settings in one command.
        ("Bật điều hòa và tắt tiếng", {True}, {True}),
        ("Tắt tiếng, bật điều hòa 22 độ", {True}, {True}),
        # Nothing stated: ambiguous wishes, settings without on/off.
        ("Nóng quá", set(), set()),
        ("Trời lạnh quá", set(), set()),
        ("Cho mát hơn chút", set(), set()),
        ("Chỉnh âm lượng", set(), set()),
        ("Set the AC to 23 degrees", set(), set()),
        ("Đặt nhiệt độ 22 độ", set(), set()),
        ("Turn up the volume", set(), set()),
        ("Bật nhạc", set(), set()),  # music, not the climate and not mute
        # Negated: nothing is stated, never the opposite.
        ("Đừng tắt điều hòa", set(), set()),
        ("Không cần bật điều hòa đâu", set(), set()),
        ("khong bat dieu hoa", set(), set()),
        ("Đừng tắt tiếng", set(), set()),
        ("Don't mute", set(), set()),
        ("Don't turn on the AC", set(), set()),
        # Contradictory: both values, so neither can be used.
        ("Tắt điều hòa rồi bật lại", {True, False}, set()),
    ],
)
def test_boolean_evidence(command: str, power: set[bool], muted: set[bool]) -> None:
    assert boolean_evidence(command) == {"power": power, "muted": muted}


@pytest.mark.parametrize(
    ("params", "command"),
    [
        ({"power": True}, "Bật điều hòa"),
        ({"power": False}, "tat dieu hoa di"),
        ({"power": True, "temperature_c": 23.0}, "Bật điều hòa 23 độ"),
        ({"muted": True}, "Tắt tiếng"),
        ({"muted": False}, "Bỏ tắt tiếng"),
        ({"direction": "UP"}, "Tăng âm lượng"),  # no boolean: nothing to check
    ],
)
def test_stated_boolean_is_grounded(params: dict[str, Any], command: str) -> None:
    assert ungrounded_booleans(params, command) == frozenset()
    assert ungrounded_params(params, command) == frozenset()


@pytest.mark.parametrize(
    ("params", "command", "bad"),
    [
        ({"power": True}, "Nóng quá", {"power"}),  # invented
        ({"power": True, "temperature_c": 25.0}, "Nóng quá", {"power", "temperature_c"}),
        ({"muted": False}, "Chỉnh âm lượng", {"muted"}),  # invented
        ({"power": True}, "Đừng tắt điều hòa", {"power"}),  # negation is not the opposite
        ({"power": False}, "Không cần bật điều hòa đâu", {"power"}),
        ({"muted": False}, "Đừng tắt tiếng", {"muted"}),
        ({"muted": True}, "Bỏ tắt tiếng", {"muted"}),  # model read it backwards
        ({"power": False}, "Bật điều hòa", {"power"}),  # opposite of what was said
        ({"power": True}, "Tắt điều hòa rồi bật lại", {"power"}),  # contradictory
        ({"power": True}, "Tắt tiếng", {"power"}),  # the verb is about the sound
        ({"muted": True}, "Tắt điều hòa", {"muted"}),  # the verb is about the climate
        ({"power": True, "temperature_c": 23.0}, "Set the AC to 23 degrees", {"power"}),
    ],
)
def test_unstated_boolean_is_ungrounded(
    params: dict[str, Any], command: str, bad: set[str]
) -> None:
    assert ungrounded_params(params, command) == bad


def test_boolean_rule_does_not_change_number_grounding() -> None:
    # Task 4.3 results are unchanged for numbers.
    assert ungrounded_params({"temperature_c": 22.0}, "Đặt nhiệt độ 22 độ") == frozenset()
    assert ungrounded_params({"temperature_c": 30.0}, "Đặt nhiệt độ 40 độ") == {"temperature_c"}
    assert ungrounded_params({"volume": 22}, "Nhiệt độ 22 độ, âm lượng 50") == {"volume"}
    assert ungrounded_params({"direction": "DOWN", "step": 1}, "giam am luong") == {"step"}


# ==================================== Task 5.1.1: volume direction and stated conflicts
def test_every_choice_parameter_of_a_setting_is_grounded() -> None:
    # Vehicle settings only; SAVE_FAVORITE_PLACE.label is not in scope of B-04.
    every = {
        name
        for intent in (Intent.SET_CLIMATE, Intent.SET_MEDIA_VOLUME)
        for name, param in INTENT_SPECS[intent].params.items()
        if isinstance(param, ChoiceParam)
    }
    assert every == set(CHOICE_PARAMS) == {"direction"}


@pytest.mark.parametrize(
    ("command", "stated"),
    [
        ("Tăng âm lượng.", {"UP"}),
        ("Tăng âm lượng lên 20.", {"UP"}),
        ("Tăng âm lượng thêm 5", {"UP"}),
        ("Vặn to lên", {"UP"}),
        ("Cho nhạc to hơn", {"UP"}),
        ("Turn the volume up", {"UP"}),
        ("louder please", {"UP"}),
        ("Giảm âm lượng.", {"DOWN"}),
        ("giam am luong", {"DOWN"}),
        ("Giảm âm lượng xuống 10.", {"DOWN"}),
        ("nho tieng xuong mot chut", {"DOWN"}),
        ("Nhỏ lại chút", {"DOWN"}),
        ("Turn the volume down by 3", {"DOWN"}),
        # Nothing stated.
        ("Phát bài Lạc Trôi.", set()),
        ("Đặt âm lượng 30.", set()),
        ("Set the volume to 30", set()),
        ("Cho âm lượng về 0", set()),
        ("Chỉnh âm lượng", set()),
        ("Đừng tăng âm lượng", set()),  # negated
        ("Tăng nhiệt độ", set()),  # a climate direction, not a volume one
        # Both ways: ambiguous.
        ("Tăng rồi giảm âm lượng", {"UP", "DOWN"}),
    ],
)
def test_direction_evidence(command: str, stated: set[str]) -> None:
    assert direction_evidence(command) == stated


@pytest.mark.parametrize(
    ("params", "command", "bad"),
    [
        ({"direction": "UP"}, "Tăng âm lượng", set()),
        ({"direction": "DOWN"}, "Tăng âm lượng", {"direction"}),  # the wrong way
        ({"direction": "UP"}, "Phát bài Lạc Trôi", {"direction"}),  # invented
        ({"direction": "UP"}, "Tăng rồi giảm âm lượng", {"direction"}),  # ambiguous
        ({"direction": "UP", "step": 20}, "Tăng âm lượng lên 20", set()),
        ({"volume": 30}, "Đặt âm lượng 30", set()),  # numbers are not choices
    ],
)
def test_ungrounded_choices(params: dict[str, Any], command: str, bad: set[str]) -> None:
    assert ungrounded_choices(params, command) == bad
    assert bad <= ungrounded_params(params, command)


@pytest.mark.parametrize(
    ("command", "stated"),
    [
        ("Tắt điều hòa và đặt điều hòa bật.", {"power"}),
        ("tat dieu hoa va dat dieu hoa bat", {"power"}),
        ("Tắt điều hòa rồi bật điều hòa", {"power"}),
        ("Tắt máy lạnh, bật máy lạnh", {"power"}),
        ("Turn off the AC and turn it on", {"power"}),
        ("Tắt tiếng rồi bật tiếng lại", {"muted"}),
        # One way only, or not about the climate: no conflict.
        ("Tắt điều hòa.", set()),
        ("Bật điều hòa.", set()),
        ("Đặt điều hòa 22 độ.", set()),
        ("Nóng quá.", set()),
        ("Tắt đèn rồi bật quạt", set()),
        ("Tắt điều hòa rồi bật nhạc", set()),
        ("Đừng tắt điều hòa, bật nó lên", set()),
    ],
)
def test_stated_conflicts(command: str, stated: set[str]) -> None:
    assert stated_conflicts(command) == stated
