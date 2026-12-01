import re

# Radon prints one line per block, e.g.  "    F 13:0 divide - A"
# (F = function, M = method, C = class). The complexity grade is the letter
# after the dash. Matching "any A-F letter" would wrongly return the block
# type, so we anchor on " - <grade>" at the end of the line.
_GRADE_LINE = re.compile(r"-\s([A-F])(?:\s*\(\d+\))?\s*$", re.MULTILINE)


def extract_complexity_grade(report):
    """Return the WORST complexity grade (A best ... F worst) in a radon report.

    - A blank report means radon found no function or class blocks, which is
      trivially simple code, so it is graded "A".
    - Anything radon printed that we cannot parse (an error) returns None.
    """
    if not report or not report.strip():
        return "A"

    grades = _GRADE_LINE.findall(report)
    if grades:
        return max(grades)  # alphabetical max = worst grade

    return None
