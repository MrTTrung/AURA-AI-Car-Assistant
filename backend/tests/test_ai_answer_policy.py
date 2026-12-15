"""Unverified figures in free answers (Task 4.5, B-07). Pure logic: no LLM."""

import pytest

from app.ai.answer_policy import CAUTION, remove_unverified_figures, unverified_figures


@pytest.mark.parametrize(
    ("sentence", "figures"),
    [
        ("Tốc độ tối đa trên cao tốc ở Việt Nam là 140 km/h.", ["140"]),
        ("Phạt từ 1 đến 3 triệu đồng.", ["3"]),
        ("Nồng độ cồn cho phép là 0,35 mg/lít khí thở.", ["0,35"]),
        ("Alcohol limit is 0.5 g/l.", ["0.5"]),
        ("Áp suất khoảng 30 đến 35 psi (207 kPa).", ["35", "207"]),
        ("Công suất khoảng 110 mã lực (hp).", ["110"]),
        ("Khoảng cách an toàn khoảng 60 mét.", ["60"]),
        ("Stopping distance is about 40 m.", ["40"]),
        ("Bình xăng 42 lít.", ["42"]),
        ("Tăng tốc 0-100 mất 9,5 giây.", ["9,5"]),
        ("Đăng kiểm mỗi 2 năm một lần.", ["2"]),
        ("Typically 55 to 70 mph.", ["70"]),
        ("It costs $200.", ["200"]),
        ("Tiết kiệm 20% nhiên liệu.", ["20"]),
        # Not regulated/specification figures: kept.
        ("Hybrid có 2 động cơ.", []),
        ("Thay dầu mỗi 5.000 đến 10.000 km.", []),
        ("Má phanh mòn còn 3mm thì thay.", []),
        ("ABS giúp xe không bị trượt.", []),
        ("Mã lỗi P0420 liên quan đến bộ xúc tác.", []),
    ],
)
def test_unverified_figures(sentence: str, figures: list[str]) -> None:
    assert unverified_figures(sentence, "câu hỏi") == figures


def test_figure_said_by_the_user_is_not_unverified() -> None:
    question = "Khoảng cách an toàn khi chạy 80 km/h là bao nhiêu?"
    assert unverified_figures("Ở 80 km/h hãy giữ khoảng cách lớn.", question) == []
    assert unverified_figures("Ở 80 km/h nên cách 60 mét.", question) == ["60"]


def test_invented_limit_is_removed_and_caution_added() -> None:
    answer = (
        "Tốc độ tối đa trên cao tốc ở Việt Nam là 140 km/h. Tuy nhiên, tốc độ thực tế "
        "tùy theo biển báo."
    )
    cleaned = remove_unverified_figures(answer, "Tốc độ tối đa trên cao tốc?", "vi")
    assert "140" not in cleaned
    assert "tùy theo biển báo" in cleaned
    assert cleaned.endswith(CAUTION["vi"])


def test_answer_made_only_of_figures_becomes_the_caution() -> None:
    cleaned = remove_unverified_figures("Toyota Vios 2020 có 110 mã lực.", "Vios?", "vi")
    assert cleaned == CAUTION["vi"]


def test_english_caution_and_abbreviation_not_split() -> None:
    answer = "Limits on U.S. highways vary by state, from 55 to 70 mph. Always check signs."
    cleaned = remove_unverified_figures(answer, "US highway speed limit?", "en")
    assert cleaned == f"Always check signs. {CAUTION['en']}"


@pytest.mark.parametrize(
    "answer",
    [
        "ABS là hệ thống chống bó cứng phanh, giúp bánh xe không bị khóa khi phanh gấp.",
        "Không nên tắt ABS khi đi đường trơn. ABS giúp bạn giữ được kiểm soát.",
        "Bạn nên dừng xe ở nơi an toàn và nghỉ ngơi.",
        "Thường nên thay dầu mỗi 5.000 đến 10.000 km, hãy xem sổ tay xe.",
    ],
)
def test_ordinary_knowledge_answer_is_unchanged(answer: str) -> None:
    assert remove_unverified_figures(answer, "câu hỏi", "vi") == answer


def test_policy_never_adds_a_figure() -> None:
    for language in ("vi", "en"):
        assert not any(ch.isdigit() for ch in CAUTION[language])  # type: ignore[index]
