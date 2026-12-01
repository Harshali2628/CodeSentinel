"""Custom AST rules for CodeSentinel.

Pylint, Bandit and Radon are run as external tools. These 16 rules are our own
checks, written on top of Python's `ast` module, so the code is parsed once
and walked without ever being executed. Each rule is a small function that
returns (line_number, message) pairs.

Public API:
    RULES               - list of Rule objects (id, name, severity, description)
    run_custom_rules()  - run every rule on a source string, return Findings
    summarize()         - count findings per severity
"""

import ast
import re
from dataclasses import asdict, dataclass
from typing import Callable, List, Tuple

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)

MAX_ARGS = 5
MAX_FUNCTION_LINES = 50
MAX_NESTING = 4


@dataclass(frozen=True)
class Finding:
    rule_id: str
    name: str
    severity: str
    line: int
    message: str

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    severity: str
    description: str
    check: Callable[[ast.AST], List[Tuple[int, str]]]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _functions(tree):
    return [n for n in ast.walk(tree) if isinstance(n, FUNCTION_NODES)]


def _call_name(node):
    """Dotted name of a Call's target: eval, subprocess.run, yaml.load ..."""
    func = node.func
    parts = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
        return ".".join(reversed(parts))
    return ""


def _is_none(node):
    return isinstance(node, ast.Constant) and node.value is None


# --------------------------------------------------------------------------
# Rules (each returns a list of (line, message))
# --------------------------------------------------------------------------
def check_bare_except(tree):
    return [
        (n.lineno, "Bare 'except:' hides real errors (even Ctrl+C); catch specific exceptions.")
        for n in ast.walk(tree)
        if isinstance(n, ast.ExceptHandler) and n.type is None
    ]


def _is_mutable_default(node):
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    return isinstance(node, ast.Call) and _call_name(node) in {"list", "dict", "set"}


def check_mutable_default(tree):
    findings = []
    for fn in _functions(tree):
        defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
        for default in defaults:
            if _is_mutable_default(default):
                findings.append(
                    (default.lineno,
                     f"Function '{fn.name}' has a mutable default argument; use None and create it inside.")
                )
    return findings


def check_eval_exec(tree):
    return [
        (n.lineno, f"'{_call_name(n)}()' can run arbitrary code; avoid it or use ast.literal_eval.")
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and _call_name(n) in {"eval", "exec"}
    ]


def check_shell_true(tree):
    findings = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        for kw in n.keywords:
            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                findings.append(
                    (n.lineno, "shell=True allows command injection; pass a list of arguments instead.")
                )
    return findings


_SECRET_NAME = re.compile(
    r"(password|passwd|pwd|secret|secret_key|api_?key|access_key|token|private_?key)$",
    re.IGNORECASE,
)


def _assigned_names(target):
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Attribute):
        return [target.attr]
    return []


def check_hardcoded_secret(tree):
    findings = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign):
            targets, value = n.targets, n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            targets, value = [n.target], n.value
        else:
            continue
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value):
            continue
        for target in targets:
            for name in _assigned_names(target):
                if _SECRET_NAME.search(name):
                    findings.append(
                        (n.lineno, f"'{name}' looks like a hardcoded secret; load it from an environment variable.")
                    )
    return findings


def check_unused_import(tree):
    imported = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for alias in n.names:
                imported.setdefault(alias.asname or alias.name.split(".")[0], n.lineno)
        elif isinstance(n, ast.ImportFrom):
            if n.module == "__future__":
                continue
            for alias in n.names:
                if alias.name != "*":
                    imported.setdefault(alias.asname or alias.name, n.lineno)

    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for n in ast.walk(tree):  # names re-exported through __all__
        if isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets
        ):
            used |= {
                c.value for c in ast.walk(n.value)
                if isinstance(c, ast.Constant) and isinstance(c.value, str)
            }
    return [
        (line, f"'{name}' is imported but never used.")
        for name, line in imported.items()
        if name not in used
    ]


def check_wildcard_import(tree):
    return [
        (n.lineno, f"'from {n.module} import *' pollutes the namespace; import names explicitly.")
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names)
    ]


def check_missing_docstring(tree):
    findings = []
    for n in ast.walk(tree):
        if isinstance(n, FUNCTION_NODES + (ast.ClassDef,)):
            if not n.name.startswith("_") and ast.get_docstring(n) is None:
                kind = "Class" if isinstance(n, ast.ClassDef) else "Function"
                findings.append((n.lineno, f"{kind} '{n.name}' has no docstring."))
    return findings


def check_too_many_arguments(tree):
    findings = []
    for fn in _functions(tree):
        args = fn.args
        count = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
        first = (args.posonlyargs + args.args)[:1]
        if first and first[0].arg in {"self", "cls"}:
            count -= 1
        if count > MAX_ARGS:
            findings.append(
                (fn.lineno, f"Function '{fn.name}' takes {count} arguments (limit {MAX_ARGS}); group them in an object.")
            )
    return findings


def check_long_function(tree):
    findings = []
    for fn in _functions(tree):
        length = fn.end_lineno - fn.lineno + 1
        if length > MAX_FUNCTION_LINES:
            findings.append(
                (fn.lineno, f"Function '{fn.name}' is {length} lines long (limit {MAX_FUNCTION_LINES}); split it up.")
            )
    return findings


_NESTING_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)


def _max_depth(node, depth=0):
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTION_NODES + (ast.ClassDef, ast.Lambda)):
            continue  # nested functions are measured on their own
        is_elif = (
            isinstance(node, ast.If)
            and isinstance(child, ast.If)
            and len(node.orelse) == 1
            and node.orelse[0] is child
        )
        child_depth = depth + 1 if isinstance(child, _NESTING_NODES) and not is_elif else depth
        best = max(best, _max_depth(child, child_depth))
    return best


def check_deep_nesting(tree):
    findings = []
    for fn in _functions(tree):
        depth = _max_depth(fn)
        if depth > MAX_NESTING:
            findings.append(
                (fn.lineno, f"Function '{fn.name}' nests blocks {depth} levels deep (limit {MAX_NESTING}); use early returns.")
            )
    return findings


def check_compare_to_none(tree):
    findings = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Compare):
            continue
        operands = [n.left] + n.comparators
        for i, op in enumerate(n.ops):
            if isinstance(op, (ast.Eq, ast.NotEq)) and (_is_none(operands[i]) or _is_none(operands[i + 1])):
                findings.append((n.lineno, "Compare with None using 'is' / 'is not', not '==' / '!='."))
    return findings


_UNSAFE_LOADERS = {
    "pickle.load", "pickle.loads", "cPickle.load", "cPickle.loads",
    "marshal.load", "marshal.loads", "dill.load", "dill.loads",
}


def check_insecure_deserialization(tree):
    return [
        (n.lineno, f"'{_call_name(n)}' can execute code from untrusted data; use json or a safe format.")
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and _call_name(n) in _UNSAFE_LOADERS
    ]


def _loader_is_safe(node):
    name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")
    return "Safe" in name


def check_unsafe_yaml_load(tree):
    findings = []
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and _call_name(n) == "yaml.load"):
            continue
        loader = next((kw.value for kw in n.keywords if kw.arg == "Loader"), None)
        if loader is None and len(n.args) > 1:
            loader = n.args[1]
        if loader is None or not _loader_is_safe(loader):
            findings.append((n.lineno, "yaml.load without a safe Loader can run code; use yaml.safe_load."))
    return findings


def check_swallowed_exception(tree):
    return [
        (n.lineno, "Exception is silently swallowed ('except: pass'); at least log it.")
        for n in ast.walk(tree)
        if isinstance(n, ast.ExceptHandler) and len(n.body) == 1 and isinstance(n.body[0], ast.Pass)
    ]


_REQUESTS_CALL = re.compile(r"^requests\.(get|post|put|delete|patch|head|options|request)$")


def check_requests_no_timeout(tree):
    findings = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and _REQUESTS_CALL.match(_call_name(n)):
            keywords = {kw.arg for kw in n.keywords}
            if "timeout" not in keywords and None not in keywords:  # None means **kwargs
                findings.append((n.lineno, "HTTP request without timeout can hang forever; pass timeout=..."))
    return findings


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
RULES = [
    Rule("CS001", "bare-except", "medium", "Bare 'except:' clause", check_bare_except),
    Rule("CS002", "mutable-default-arg", "medium", "Mutable default argument", check_mutable_default),
    Rule("CS003", "eval-exec", "high", "Use of eval() or exec()", check_eval_exec),
    Rule("CS004", "shell-true", "high", "subprocess call with shell=True", check_shell_true),
    Rule("CS005", "hardcoded-secret", "high", "Password/token/API key assigned a string literal", check_hardcoded_secret),
    Rule("CS006", "unused-import", "low", "Imported name never used", check_unused_import),
    Rule("CS007", "wildcard-import", "low", "from module import *", check_wildcard_import),
    Rule("CS008", "missing-docstring", "low", "Public function or class without a docstring", check_missing_docstring),
    Rule("CS009", "too-many-arguments", "low", f"More than {MAX_ARGS} arguments", check_too_many_arguments),
    Rule("CS010", "long-function", "low", f"Function longer than {MAX_FUNCTION_LINES} lines", check_long_function),
    Rule("CS011", "deep-nesting", "medium", f"Blocks nested more than {MAX_NESTING} levels", check_deep_nesting),
    Rule("CS012", "compare-to-none", "low", "'== None' instead of 'is None'", check_compare_to_none),
    Rule("CS013", "insecure-deserialization", "high", "pickle/marshal/dill load of data", check_insecure_deserialization),
    Rule("CS014", "unsafe-yaml-load", "high", "yaml.load without a safe Loader", check_unsafe_yaml_load),
    Rule("CS015", "swallowed-exception", "medium", "except block that only passes", check_swallowed_exception),
    Rule("CS016", "requests-no-timeout", "medium", "requests call without a timeout", check_requests_no_timeout),
]


def run_custom_rules(code):
    """Run every rule on `code`. Returns [] if the code does not parse."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    findings = []
    for rule in RULES:
        for line, message in rule.check(tree):
            findings.append(Finding(rule.rule_id, rule.name, rule.severity, line, message))
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.line, f.rule_id))
    return findings


def summarize(findings):
    counts = {"high": 0, "medium": 0, "low": 0}
    for finding in findings:
        counts[finding.severity] += 1
    return counts
