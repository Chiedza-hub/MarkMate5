"""Deterministic, LLM-free grading helpers: numeric answer extraction and
tolerance/rounding-aware comparison. Cambridge mark schemes phrase accuracy
marks like "Accept 0.83193 to at least 3sf." -- an exact string match against
the model answer would reject a correct answer written to different
precision, so comparisons round both values to the same number of
significant figures (or use an absolute tolerance) before comparing.
"""

import re
from math import floor, log10

_NUMBER_RE = re.compile(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?")


def extract_final_numeric_answer(text: str) -> float | None:
    """Returns the last number appearing in text, or None if there isn't one."""
    matches = _NUMBER_RE.findall(text)
    if not matches:
        return None
    return float(matches[-1])


def _round_to_sig_figs(value: float, sig_figs: int) -> float:
    if value == 0:
        return 0.0
    digits = sig_figs - int(floor(log10(abs(value)))) - 1
    return round(value, digits)


def numeric_answers_match(
    actual: float, expected: float, *, sig_figs: int = 3, abs_tol: float | None = None
) -> bool:
    """Compares two numeric answers with rounding/tolerance awareness rather
    than exact equality. Pass abs_tol for an absolute-tolerance comparison;
    otherwise both values are rounded to sig_figs significant figures.
    """
    if abs_tol is not None:
        return abs(actual - expected) <= abs_tol
    return _round_to_sig_figs(actual, sig_figs) == _round_to_sig_figs(expected, sig_figs)
