import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors

# Load environment variables (.env)
load_dotenv()

# Model names get retired over time, so the name lives in .env:
#   GEMINI_MODEL=gemini-3.8-flash
# If it is not set, this default is used.
DEFAULT_MODEL = "gemini-3.8-flash"

_client = None


def _get_client():
    """Create the Gemini client on first use (importing this module never needs a key)."""
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY not found. Add it to your .env file.")
        _client = genai.Client(api_key=api_key)
    return _client


class AIServiceError(RuntimeError):
    """Gemini could not be reached or kept failing. The message is user-friendly."""


# 429 = rate limit, 5xx = Google-side overload (for example "503 high demand").
# These are usually temporary, so they are retried; other errors are not.
RETRYABLE_CODES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
BASE_DELAY_SECONDS = 2  # waits 2s, 4s, 8s between attempts


def _generate(prompt):
    """Send one prompt to Gemini and return the response text.

    Retries temporary errors with exponential backoff, then raises
    AIServiceError with a clear message instead of a raw traceback.
    """
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    last_error = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = _get_client().models.generate_content(
                model=model_name,
                contents=prompt,
            )
        except errors.APIError as exc:
            if exc.code == 404:
                raise AIServiceError(
                    f"Model '{model_name}' was not found. Set GEMINI_MODEL in your "
                    ".env file to a model that is available to your API key."
                ) from exc
            if exc.code not in RETRYABLE_CODES:
                raise AIServiceError(
                    f"Gemini request failed ({exc.code}): {exc.message}"
                ) from exc

            last_error = exc
            if attempt < MAX_ATTEMPTS:
                time.sleep(BASE_DELAY_SECONDS * 2 ** (attempt - 1))
            continue

        if not response.text:
            raise AIServiceError("Gemini returned an empty response. Please try again.")
        return response.text

    raise AIServiceError(
        f"Gemini is busy right now (error {last_error.code}). "
        "Please try again in a minute."
    ) from last_error


def review_code(code):
    """
    Reviews Python code using Gemini AI.
    """

    prompt = f"""
You are a Senior Python Software Engineer.

Analyze the following Python code.

Respond using EXACTLY these headings:

## Summary

## Bugs

## Performance Improvements

## Code Quality Suggestions

## Best Practices

## Time Complexity

## Space Complexity

## Code Explanation

Keep each section concise and professional.

Code:

{code}
"""

    return _generate(prompt)


def refactor_code(code):
    """
    Refactors Python code using Gemini AI.
    """

    prompt = f"""
You are a Senior Python Software Engineer.

Refactor the following Python code.

Requirements:
- Improve readability
- Follow PEP8
- Add docstrings
- Add type hints where appropriate
- Improve variable names
- Preserve functionality

Return ONLY the refactored Python code.
Do not include explanations or markdown fences.

Code:

{code}
"""

    return _generate(prompt)


def generate_test_cases(code):
    """
    Generates PyTest test cases using Gemini AI.
    """

    prompt = f"""
You are a Senior Python Test Engineer.

Generate production-quality PyTest test cases for the following Python code.

Requirements:
- Use pytest
- Cover normal cases
- Cover edge cases
- Cover invalid inputs
- Return ONLY Python code
- Do not include explanations
- Do not use markdown fences

Code:

{code}
"""

    return _generate(prompt)


def _import_header(module_name):
    """Python code that loads uploads/<module_name>.py under a safe name.

    A normal "from uploads.<name> import *" breaks when the uploaded file has a
    name that is not a valid Python identifier (for example "1.py" or
    "my-file.py"), so the file is loaded by its path instead.
    """
    return (
        "import importlib.util\n"
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "_source = Path(__file__).resolve().parent / \"uploads\" / "
        f"{module_name + '.py'!r}\n"
        "_spec = importlib.util.spec_from_file_location(\"module_under_test\", _source)\n"
        "module_under_test = importlib.util.module_from_spec(_spec)\n"
        "sys.modules[\"module_under_test\"] = module_under_test\n"
        "_spec.loader.exec_module(module_under_test)\n"
        "from module_under_test import *  # noqa: E402,F401,F403\n"
    )


def _is_module_import(line):
    """True for lines that try to import the code under test."""
    stripped = line.strip()
    return stripped.startswith(
        ("from uploads", "import uploads", "from module_under_test")
    )


def generate_unit_tests(code, module_name):
    prompt = f"""
You are an expert Python developer.

Generate professional PyTest unit tests.

Rules:
1. Return ONLY executable Python code.
2. Do NOT use markdown.
3. Do NOT explain anything.
4. Do NOT rewrite the original functions.
5. Everything defined in the code below (functions, classes, variables) is
   ALREADY imported into the test file. Do NOT write any import line for it.
   You may import pytest and standard library modules.
6. Use pytest.
7. Cover normal cases.
8. Cover edge cases.
9. Use meaningful test function names.

Python Code:

{code}
"""

    cleaned_code = (
        _generate(prompt)
        .replace("```python", "")
        .replace("```", "")
    )

    # Remove invalid control-like tokens and any import of the code under test
    # (the safe import is added below).
    cleaned_lines = []
    for line in cleaned_code.splitlines():
        if line.strip().startswith("<") and line.strip().endswith(">"):
            continue
        if _is_module_import(line):
            continue
        cleaned_lines.append(line)

    body = "\n".join(cleaned_lines).strip()
    return _import_header(module_name) + "\n" + body + "\n"
