from utils.score_helper import (
    calculate_overall_score,
    generate_final_verdict,
    generate_recommendations,
)

VALID = "No Syntax Errors Found"
CLEAN_BANDIT = "No issues identified."


def test_perfect_file_scores_100_when_tests_not_run():
    assert calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A") == 100


def test_perfect_file_scores_100_when_tests_pass():
    assert calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A", "Passed ✅") == 100


def test_failed_tests_lower_the_score():
    passed = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A", "Passed ✅")
    failed = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A", "Failed ❌")
    assert failed == 85
    assert failed < passed


def test_syntax_error_loses_syntax_marks():
    good = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A")
    bad = calculate_overall_score(10.0, "Syntax Error: invalid syntax", CLEAN_BANDIT, "A")
    assert good - bad == 25  # 20 of 80 marks, scaled to 100


def test_missing_pylint_score_does_not_crash():
    assert calculate_overall_score(None, VALID, CLEAN_BANDIT, "A") == 69


def test_security_warnings_lose_security_marks():
    clean = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A")
    risky = calculate_overall_score(10.0, VALID, "Issue: [B602] shell=True", "A")
    assert risky < clean


def test_worse_complexity_grade_lowers_score():
    a = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A")
    c = calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "C")
    assert c < a


def test_score_never_exceeds_100():
    assert calculate_overall_score(10.0, VALID, CLEAN_BANDIT, "A", "Passed ✅") <= 100


def test_recommendations_for_clean_code():
    strengths, improvements = generate_recommendations(VALID, 9.5, CLEAN_BANDIT, "A")
    assert any("syntax" in s.lower() for s in strengths)
    assert improvements == []


def test_recommendations_flag_security_and_syntax():
    _, improvements = generate_recommendations(
        "Syntax Error: bad", 5.0, "Issue: [B602]", "A"
    )
    text = " ".join(improvements)
    assert "syntax" in text.lower()
    assert "Bandit" in text


def test_verdict_bands():
    assert "Ready for Production" in generate_final_verdict(95)[1]
    assert "Good Quality" in generate_final_verdict(80)[1]
    assert "Requires Improvement" in generate_final_verdict(65)[1]
    assert "Not Recommended" in generate_final_verdict(30)[1]
