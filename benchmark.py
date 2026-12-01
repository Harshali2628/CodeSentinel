"""Benchmark the CodeSentinel analysis pipeline on a folder of Python code.

Usage:
    python benchmark.py PATH [--limit N] [--max-kb 200] [--ai]

PATH is a folder that contains Python projects, ideally one sub-folder per
project (for example 100 cloned repositories). For every .py file it runs the
same stages as the app: syntax check, custom AST rules, Pylint, Bandit, Radon
and the overall score, and it measures the wall-clock time per file.

With --ai it also times the Gemini review (needs GEMINI_API_KEY).

Results are printed and saved to benchmark_results.csv. Quote only these
numbers on your resume: they are measured, not estimated.
"""

import argparse
import csv
import statistics
import time
from pathlib import Path

from utils.radon_helper import extract_complexity_grade
from utils.rules import run_custom_rules
from utils.score_helper import calculate_overall_score
from utils.static_analysis import extract_pylint_score, run_bandit, run_pylint, run_radon
from utils.syntax_checker import check_syntax

SKIP_DIRS = {
    "venv", ".venv", "env", "site-packages", "__pycache__", ".git",
    "node_modules", "build", "dist", ".tox", ".mypy_cache",
}


def find_python_files(root):
    files = []
    for path in sorted(Path(root).rglob("*.py")):
        if not SKIP_DIRS.intersection(path.parts):
            files.append(path)
    return files


def project_name(root, path):
    """Top-level folder under root (one folder = one codebase)."""
    relative = path.relative_to(root)
    return relative.parts[0] if len(relative.parts) > 1 else "(root)"


def analyse_file(path, use_ai=False):
    started = time.perf_counter()
    row = {"file": str(path), "status": "ok", "seconds": 0.0, "ai_seconds": ""}

    try:
        code = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        row["status"] = "unreadable"
        return row

    ok, message = check_syntax(code)
    if not ok:
        row["status"] = "syntax_error"
        row["seconds"] = round(time.perf_counter() - started, 2)
        return row

    pylint_report = run_pylint(str(path))
    pylint_score = extract_pylint_score(pylint_report)
    bandit_report = run_bandit(str(path))
    grade = extract_complexity_grade(run_radon(str(path)))
    findings = run_custom_rules(code)

    row.update(
        pylint_score=pylint_score,
        complexity_grade=grade,
        custom_findings=len(findings),
        high_findings=sum(1 for f in findings if f.severity == "high"),
        overall_score=calculate_overall_score(pylint_score, message, bandit_report, grade),
    )
    row["seconds"] = round(time.perf_counter() - started, 2)

    if use_ai:
        from utils.ai_reviewer import review_code

        ai_started = time.perf_counter()
        try:
            review_code(code)
            row["ai_seconds"] = round(time.perf_counter() - ai_started, 2)
        except Exception as exc:  # no key, quota, network ...
            row["status"] = f"ai_error: {type(exc).__name__}"

    return row


def percentile(values, pct):
    ordered = sorted(values)
    index = min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="folder containing Python projects")
    parser.add_argument("--limit", type=int, default=0, help="analyse at most N files")
    parser.add_argument("--max-kb", type=int, default=200, help="skip files larger than this")
    parser.add_argument("--ai", action="store_true", help="also time the Gemini review")
    args = parser.parse_args()

    root = Path(args.path)
    files = [f for f in find_python_files(root) if f.stat().st_size <= args.max_kb * 1024]
    if args.limit:
        files = files[: args.limit]
    if not files:
        raise SystemExit(f"No Python files found under {root}")

    print(f"Analysing {len(files)} files...")
    rows = []
    for i, path in enumerate(files, start=1):
        row = analyse_file(path, args.ai)
        row["project"] = project_name(root, path)
        rows.append(row)
        print(f"[{i}/{len(files)}] {row['seconds']:>5}s  {row['status']:<12} {path.name}")

    analysed = [r for r in rows if r["status"] not in {"unreadable", "syntax_error"}]
    times = [r["seconds"] for r in analysed]
    projects = {r["project"] for r in rows}

    print("\n=== Benchmark summary ===")
    print(f"Python projects (top-level folders): {len(projects)}")
    print(f"Files found: {len(rows)} | analysed: {len(analysed)} | "
          f"syntax errors: {sum(r['status'] == 'syntax_error' for r in rows)} | "
          f"unreadable: {sum(r['status'] == 'unreadable' for r in rows)}")
    if times:
        print(f"Time per file (static pipeline): mean {statistics.mean(times):.1f}s, "
              f"median {statistics.median(times):.1f}s, p95 {percentile(times, 95):.1f}s, max {max(times):.1f}s")
        under_2_min = sum(t < 120 for t in times) / len(times) * 100
        print(f"Files finished in under 2 minutes: {under_2_min:.0f}%")
        print(f"Custom-rule findings: {sum(r.get('custom_findings', 0) for r in analysed)} "
              f"({sum(r.get('high_findings', 0) for r in analysed)} high severity)")
    ai_times = [r["ai_seconds"] for r in rows if r["ai_seconds"] != ""]
    if ai_times:
        print(f"Gemini review time: mean {statistics.mean(ai_times):.1f}s, max {max(ai_times):.1f}s")

    fields = ["project", "file", "status", "seconds", "ai_seconds", "pylint_score",
              "complexity_grade", "custom_findings", "high_findings", "overall_score"]
    with open("benchmark_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print("\nSaved benchmark_results.csv")


if __name__ == "__main__":
    main()
