from chaoxing_ng.models import Question
from chaoxing_ng.tiku.answer_check import (
    answer_to_field,
    check_answer,
    check_single,
    cut,
    normalize_answer_text,
    random_answer,
)


class Provider:
    true_list = []
    false_list = []
    is_manual = False
    skip_answer_validation = False


def test_cut_uses_first_separator_with_multiple_parts():
    assert cut("A, B") == ["A", "B"]
    assert cut("A") == ["A"]


def test_single_answer_rejects_strong_separators():
    assert check_single("A, B")
    assert check_single("维护国家主权、安全、发展利益")
    assert not check_single("A\nB")


def test_judgement_validation():
    assert check_answer("正确", "judgement", Provider())
    assert not check_answer("也许", "judgement", Provider())


def test_answer_to_field_matches_option_content():
    question = Question(
        id="q1",
        title="水果?",
        options="A.苹果\nB.香蕉",
        type="single",
    )
    assert answer_to_field(question, "A.苹果", Provider()) == "A"
    assert answer_to_field(question, "香蕉", Provider()) == "B"
    assert answer_to_field(question, "B", Provider()) == "B"
    assert answer_to_field(question, "梨", Provider()) == ""


def test_answer_to_field_multiple_sorted_by_option_order():
    question = Question(
        id="q1",
        title="水果?",
        options="A.苹果\nB.香蕉\nC.橘子",
        type="multiple",
    )
    assert answer_to_field(question, "橘子,苹果", Provider()) == "AC"


def test_answer_to_field_judgement():
    question = Question(id="q1", title="对吗?", options="", type="judgement")
    assert answer_to_field(question, "对", Provider()) == "true"
    assert answer_to_field(question, "错", Provider()) == "false"


def test_normalize_answer_text_maps_judgement_words():
    assert normalize_answer_text("对") == "TRUE"
    assert normalize_answer_text("错误") == "FALSE"


def test_random_answer_uses_option_letters():
    options = "A.苹果\nB.香蕉\nC.橘子"
    assert random_answer(options, "single") in {"A", "B", "C"}
    guess = random_answer(options, "multiple")
    assert len(guess) >= 2
    assert set(guess) <= {"A", "B", "C"}
    assert random_answer("", "single") == ""
