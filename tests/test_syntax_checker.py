from utils.syntax_checker import check_syntax


def test_valid_code_passes():
    ok, message = check_syntax("def add(a, b):\n    return a + b\n")
    assert ok is True
    assert message == "No Syntax Errors Found"


def test_missing_colon_is_reported():
    ok, message = check_syntax("def add(a, b)\n    return a + b\n")
    assert ok is False
    assert message.startswith("Syntax Error")


def test_unclosed_bracket_is_reported():
    ok, message = check_syntax("values = [1, 2, 3\n")
    assert ok is False


def test_empty_string_is_valid():
    ok, _ = check_syntax("")
    assert ok is True
