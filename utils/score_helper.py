
# -------------------------------------------------------
# Score Helper Functions
# -------------------------------------------------------

def _syntax_ok(syntax_message):
    """check_syntax() returns 'No Syntax Errors Found' for valid code and
    'Syntax Error: ...' for invalid code, so test the prefix, not the word."""
    return not str(syntax_message).startswith("Syntax Error")


def calculate_overall_score(
    pylint_score,
    syntax_message,
    bandit_report,
    complexity_grade,
    test_status="Not Run",
):
    """Overall quality score from 0 to 100.

    Weights: syntax 20, pylint 25, security 20, complexity 15, tests 20.
    The 20 test marks only count once tests have actually been run; until then
    the score is scaled over the other 80 marks, so a clean file can reach 100.
    """
    points = 0
    max_points = 80

    # Syntax (20)
    if _syntax_ok(syntax_message):
        points += 20

    # Pylint (25)
    try:
        points += round((float(pylint_score) / 10) * 25)
    except (TypeError, ValueError):
        pass

    # Security (20)
    if "No issues" in bandit_report:
        points += 20

    # Complexity (15)
    complexity_marks = {"A": 15, "B": 13, "C": 10, "D": 7, "E": 4, "F": 2}
    points += complexity_marks.get(complexity_grade, 0)

    # Unit testing (20), only when tests were run
    if "Passed" in test_status:
        points += 20
        max_points = 100
    elif "Failed" in test_status:
        points += 5
        max_points = 100

    return min(100, round(points / max_points * 100))


def generate_recommendations(
    syntax_message,
    pylint_score,
    bandit_report,
    complexity_grade,
):
    strengths = []
    improvements = []

    # Syntax
    if _syntax_ok(syntax_message):
        strengths.append("✔ No syntax errors detected.")
    else:
        improvements.append("• Fix syntax errors before execution.")

    # Pylint
    try:
        score = float(pylint_score)

        if score >= 9:
            strengths.append("✔ Excellent code quality based on Pylint.")
        elif score >= 7:
            strengths.append("✔ Good coding practices followed.")
        else:
            improvements.append("• Improve code quality to increase the Pylint score.")
    except (TypeError, ValueError):
        pass

    # Security
    if "No issues" in bandit_report:
        strengths.append("✔ No security issues detected by Bandit.")
    else:
        improvements.append("• Review and resolve security warnings reported by Bandit.")

    # Complexity
    if complexity_grade == "A":
        strengths.append("✔ Low code complexity and high maintainability.")
    elif complexity_grade == "B":
        strengths.append("✔ Good maintainability.")
    elif complexity_grade is not None:
        improvements.append(
            "• Reduce cyclomatic complexity by refactoring complex functions."
        )

    return strengths, improvements

def generate_final_verdict(overall_score):
    if overall_score >= 90:
        return (
            "The submitted code demonstrates excellent coding standards, "
            "good maintainability, and minimal security risks.",
            "✅ Ready for Production",
        )

    elif overall_score >= 75:
        return (
            "The code is well written and maintainable. "
            "A few improvements can further enhance quality.",
            "🟢 Good Quality - Minor Improvements Recommended",
        )

    elif overall_score >= 60:
        return (
            "The code is functional but contains areas that should be "
            "refactored to improve readability, maintainability, and security.",
            "🟡 Requires Improvement",
        )

    else:
        return (
            "The code has significant quality issues that should be resolved "
            "before deployment.",
            "🔴 Not Recommended for Production",
        )
