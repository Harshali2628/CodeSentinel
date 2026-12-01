import pytest

from utils import ai_reviewer


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def generate_content(self, model, contents):
        self.calls.append({"model": model, "contents": contents})
        return FakeResponse(self.text)


class FakeClient:
    def __init__(self, text):
        self.models = FakeModels(text)


@pytest.fixture
def fake_client(monkeypatch):
    def install(text="mocked"):
        client = FakeClient(text)
        monkeypatch.setattr(ai_reviewer, "_get_client", lambda: client)
        return client

    return install


def test_review_code_returns_model_text_and_sends_the_code(fake_client):
    client = fake_client("## Summary\nLooks fine")
    result = ai_reviewer.review_code("print(1)")
    assert result == "## Summary\nLooks fine"
    assert "print(1)" in client.models.calls[0]["contents"]


def test_default_model_is_used_when_env_not_set(fake_client, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    client = fake_client()
    ai_reviewer.review_code("x = 1")
    assert client.models.calls[0]["model"] == ai_reviewer.DEFAULT_MODEL


def test_model_name_can_be_changed_from_env(fake_client, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "some-other-model")
    client = fake_client()
    ai_reviewer.refactor_code("x = 1")
    assert client.models.calls[0]["model"] == "some-other-model"


def test_generate_unit_tests_strips_fences_and_control_lines(fake_client):
    raw = "```python\n<ctrl_token>\nimport pytest\n\ndef test_a():\n    assert True\n```"
    fake_client(raw)
    tests = ai_reviewer.generate_unit_tests("def a(): pass", "calculator")
    assert "```" not in tests
    assert "<ctrl_token>" not in tests
    assert "import pytest" in tests


def test_generate_unit_tests_loads_the_uploaded_module_by_path(fake_client):
    fake_client("def test_a():\n    pass")
    tests = ai_reviewer.generate_unit_tests("def a(): pass", "calculator")
    assert "'calculator.py'" in tests
    assert "from module_under_test import *" in tests


def test_generate_unit_tests_drops_ai_written_module_imports(fake_client):
    fake_client("from uploads.1 import *\nimport pytest\n\ndef test_a():\n    pass")
    tests = ai_reviewer.generate_unit_tests("a = 1", "1")
    assert "from uploads" not in tests


def test_generated_tests_work_for_a_file_named_1_py(fake_client, tmp_path):
    """Regression: an upload named 1.py used to give 'from uploads.1 import *'."""
    import subprocess, sys
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / "1.py").write_text("a = {'name': 'harshu'}\n")
    fake_client("def test_name():\n    assert a['name'] == 'harshu'\n")
    tests = ai_reviewer.generate_unit_tests("a = {'name': 'harshu'}", "1")
    (tmp_path / "test_generated.py").write_text(tests)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "test_generated.py", "-q", "-p", "no:cacheprovider"],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_missing_api_key_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(ai_reviewer, "_client", None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai_reviewer, "load_dotenv", lambda: None)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        ai_reviewer._get_client()


# ---------------------------------------------------------------- retries
from google.genai import errors  # noqa: E402


def api_error(cls, code):
    return cls(code, {"error": {"code": code, "message": "boom", "status": "X"}})


class FlakyModels:
    """Returns or raises the given outcomes one by one."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, model, contents):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


@pytest.fixture
def flaky(monkeypatch):
    sleeps = []
    monkeypatch.setattr(ai_reviewer.time, "sleep", sleeps.append)

    def install(outcomes):
        client = type("C", (), {})()
        client.models = FlakyModels(outcomes)
        monkeypatch.setattr(ai_reviewer, "_get_client", lambda: client)
        return client.models, sleeps

    return install


def test_503_is_retried_with_backoff_then_succeeds(flaky):
    busy = api_error(errors.ServerError, 503)
    models, sleeps = flaky([busy, busy, "all good"])
    assert ai_reviewer.review_code("x = 1") == "all good"
    assert models.calls == 3
    assert sleeps == [2, 4]


def test_429_rate_limit_is_retried(flaky):
    models, _ = flaky([api_error(errors.ClientError, 429), "ok"])
    assert ai_reviewer.review_code("x = 1") == "ok"
    assert models.calls == 2


def test_gives_up_after_max_attempts_with_a_friendly_message(flaky):
    busy = api_error(errors.ServerError, 503)
    models, sleeps = flaky([busy] * ai_reviewer.MAX_ATTEMPTS)
    with pytest.raises(ai_reviewer.AIServiceError, match="busy"):
        ai_reviewer.review_code("x = 1")
    assert models.calls == ai_reviewer.MAX_ATTEMPTS
    assert sleeps == [2, 4, 8]  # no sleep after the last attempt


def test_404_is_not_retried_and_mentions_gemini_model(flaky):
    models, sleeps = flaky([api_error(errors.ClientError, 404)])
    with pytest.raises(ai_reviewer.AIServiceError, match="GEMINI_MODEL"):
        ai_reviewer.review_code("x = 1")
    assert models.calls == 1
    assert sleeps == []


def test_other_client_errors_are_not_retried(flaky):
    models, _ = flaky([api_error(errors.ClientError, 400)])
    with pytest.raises(ai_reviewer.AIServiceError, match="400"):
        ai_reviewer.review_code("x = 1")
    assert models.calls == 1


def test_empty_response_raises_a_friendly_error(flaky):
    flaky([""])
    with pytest.raises(ai_reviewer.AIServiceError, match="empty"):
        ai_reviewer.review_code("x = 1")
