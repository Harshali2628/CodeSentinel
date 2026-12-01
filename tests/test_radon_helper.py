from utils.radon_helper import extract_complexity_grade


def test_ignores_block_type_letter():
    # 'F' is the block type (function). The grade is the letter after the dash.
    report = "calculator.py\n    F 1:0 add - A\n    F 5:0 subtract - A\n"
    assert extract_complexity_grade(report) == "A"


def test_returns_worst_grade():
    report = "    F 1:0 a - A\n    F 5:0 b - C\n    M 9:4 c - B\n"
    assert extract_complexity_grade(report) == "C"


def test_accepts_grade_with_score_in_brackets():
    assert extract_complexity_grade("    F 1:0 big - D (24)\n") == "D"


def test_blank_report_means_no_complex_blocks():
    assert extract_complexity_grade("") == "A"
    assert extract_complexity_grade("   \n") == "A"


def test_unparseable_output_returns_none():
    assert extract_complexity_grade("Error: something broke") is None
