"""Transparent, deterministic scoring formulas (0-100 total).

Every point in the final score comes from one of these plain functions.
The LLM is never involved here.
"""


def ratio_score(max_points: float, passing: int, total: int) -> float:
    """``max_points`` shared proportionally: e.g. 25 * passing / total."""
    if total == 0:
        return 0.0
    return round(max_points * passing / total, 2)


def broken_links_score(broken_count: int) -> float:
    """25 points, minus 5 per broken internal link, never below zero."""
    return float(max(0, 25 - 5 * broken_count))


def points_if(condition: bool, points: float) -> float:
    return float(points) if condition else 0.0


def overall_score(metric_scores: list[float]) -> float:
    return round(sum(metric_scores), 2)


def grade_for_score(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"
