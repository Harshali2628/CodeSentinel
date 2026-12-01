from pathlib import Path

import pytest

from utils.rules import RULES, run_custom_rules, summarize

ROOT = Path(__file__).resolve().parent.parent

LONG_FUNCTION = "def big():\n" + "    x = 1\n" * 60

# rule_id -> (code that SHOULD trigger it, code that should NOT)
CASES = {
    "CS001": ("try:\n    x = 1\nexcept:\n    x = 2\n",
              "try:\n    x = 1\nexcept ValueError:\n    x = 2\n"),
    "CS002": ("def f(x, items=[]):\n    return items\n",
              "def f(x, items=None):\n    return items or []\n"),
    "CS003": ("result = eval('1 + 1')\n",
              "import ast\nresult = ast.literal_eval('1')\n"),
    "CS004": ("import subprocess\nsubprocess.run('ls', shell=True)\n",
              "import subprocess\nsubprocess.run(['ls'])\n"),
    "CS005": ("password = 'hunter2'\n",
              "import os\npassword = os.environ['PASSWORD']\n"),
    "CS006": ("import os\nimport sys\nprint(sys.argv)\n",
              "import os\nimport sys\nprint(os.name, sys.argv)\n"),
    "CS007": ("from math import *\n",
              "from math import sqrt\nprint(sqrt(4))\n"),
    "CS008": ("def compute():\n    return 1\n",
              "def compute():\n    \"\"\"Return one.\"\"\"\n    return 1\n"),
    "CS009": ("def f(a, b, c, d, e, g):\n    return a\n",
              "def f(a, b, c, d, e):\n    return a\n"),
    "CS010": (LONG_FUNCTION,
              "def small():\n    return 1\n"),
    "CS011": ("def f(a):\n    if a:\n        for i in a:\n            while i:\n"
              "                if i:\n                    with open('x') as fh:\n"
              "                        pass\n",
              # a long if/elif chain is NOT deep nesting
              "def f(a):\n    if a == 1:\n        pass\n    elif a == 2:\n        pass\n"
              "    elif a == 3:\n        pass\n    elif a == 4:\n        pass\n"
              "    elif a == 5:\n        pass\n    elif a == 6:\n        pass\n"),
    "CS012": ("x = 1\nif x == None:\n    pass\n",
              "x = 1\nif x is None:\n    pass\n"),
    "CS013": ("import pickle\ndata = pickle.loads(b'')\n",
              "import json\ndata = json.loads('{}')\n"),
    "CS014": ("import yaml\ndata = yaml.load('a: 1')\n",
              "import yaml\ndata = yaml.load('a: 1', Loader=yaml.SafeLoader)\n"),
    "CS015": ("try:\n    x = 1\nexcept ValueError:\n    pass\n",
              "try:\n    x = 1\nexcept ValueError:\n    x = 0\n"),
    "CS016": ("import requests\nrequests.get('http://example.com')\n",
              "import requests\nrequests.get('http://example.com', timeout=5)\n"),
}


def ids(code):
    return {f.rule_id for f in run_custom_rules(code)}


def test_at_least_15_rules_with_unique_ids():
    assert len(RULES) >= 15
    assert len({r.rule_id for r in RULES}) == len(RULES)


def test_every_rule_has_a_test_case():
    assert {r.rule_id for r in RULES} == set(CASES)


@pytest.mark.parametrize("rule_id", sorted(CASES))
def test_rule_flags_bad_code(rule_id):
    bad, _ = CASES[rule_id]
    assert rule_id in ids(bad)


@pytest.mark.parametrize("rule_id", sorted(CASES))
def test_rule_accepts_good_code(rule_id):
    _, good = CASES[rule_id]
    assert rule_id not in ids(good)


def test_invalid_syntax_returns_no_findings():
    assert run_custom_rules("def broken(:\n") == []


def test_findings_are_sorted_high_severity_first():
    code = "import os\npassword = 'x'\ntry:\n    pass\nexcept:\n    pass\n"
    severities = [f.severity for f in run_custom_rules(code)]
    order = {"high": 0, "medium": 1, "low": 2}
    assert severities == sorted(severities, key=order.get)


def test_summarize_counts_by_severity():
    counts = summarize(run_custom_rules("password = 'x'\n"))
    assert counts["high"] == 1
    assert sum(counts.values()) == 1


def test_sample_security_file_is_flagged():
    code = (ROOT / "sample_codes" / "security_test.py").read_text(encoding="utf-8")
    assert "CS004" in ids(code)


def test_clean_sample_has_no_high_severity_findings():
    code = (ROOT / "sample_codes" / "calculator.py").read_text(encoding="utf-8")
    assert summarize(run_custom_rules(code))["high"] == 0
