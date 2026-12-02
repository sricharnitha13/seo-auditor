"""Gemini advisor: turns the finished audit into prioritized actions.

Grounding contract (enforced by construction, not by trust):
- Gemini receives ONLY the structured audit summary built below.
  Raw HTML is never in scope here, and no score is ever sent back
  through the model -- it can only write words around Python's numbers.
- If Gemini is missing, rate-limited, or returns bad JSON, we fall back
  to deterministic actions derived from the same summary.
"""

import asyncio
import json
import os

from app.models import AuditResult, LLMAction

MAX_ACTIONS = 5


def build_audit_summary(result: AuditResult) -> dict:
    """The exact JSON given to Gemini: scores, URLs and findings only."""
    return {
        "url": result.url,
        "pages_crawled": result.pages_crawled,
        "pages": result.pages,
        "overall_score": result.overall_score,
        "grade": result.grade,
        "spa_warning": result.spa_warning,
        "metrics": [
            {
                "key": metric.key,
                "name": metric.name,
                "score": metric.score,
                "max_score": metric.max_score,
                "passed": metric.passed,
                "summary": metric.summary,
                "details": metric.details,
            }
            for metric in result.metrics
        ],
        "broken_links": [link.model_dump() for link in result.broken_links],
    }


_FIX_GUIDE = {
    "title_meta": "Rewrite the failing titles to 30-60 chars and meta descriptions to 70-160 chars, one unique pair per page.",
    "broken_links": "Point each broken internal link at a live page (or add a redirect) and re-crawl to confirm zero 4xx/5xx.",
    "headings": "Give each failing page exactly one descriptive H1 (10-70 chars) and close skipped heading levels.",
    "structured_data": "Add valid Schema.org JSON-LD (Organization/Product/FAQPage as relevant) to the pages missing it.",
    "indexability": "Fix the failing sub-checks: canonical tags, accidental noindex, robots.txt bot rules, or a sitemap/llms.txt file.",
}


def fallback_actions(summary: dict) -> list[LLMAction]:
    """Deterministic recommendations when Gemini cannot be used."""
    failing = sorted(
        (m for m in summary["metrics"] if m["score"] < m["max_score"]),
        key=lambda m: m["score"] / m["max_score"] if m["max_score"] else 1,
    )
    actions = [
        LLMAction(
            priority=index + 1,
            title=f"Fix: {metric['name']}",
            impact="High" if metric["max_score"] >= 25 else "Medium",
            effort="Medium",
            specific_fix_this_week=_FIX_GUIDE.get(metric["key"], metric["summary"]),
            evidence_from_audit=metric["summary"],
        )
        for index, metric in enumerate(failing[:MAX_ACTIONS])
    ]
    if not actions:
        actions.append(
            LLMAction(
                priority=1,
                title="Maintain current SEO health",
                impact="Low",
                effort="Low",
                specific_fix_this_week="Re-run this audit weekly and watch for new broken links or missing metadata.",
                evidence_from_audit=f"All 5 metrics passed with an overall score of {summary['overall_score']}/100.",
            )
        )
    return actions


def _parse_actions(response_text: str) -> list[LLMAction]:
    cleaned = response_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    parsed = json.loads(cleaned)
    raw_actions = parsed["actions"] if isinstance(parsed, dict) else parsed
    actions = [LLMAction.model_validate(item) for item in raw_actions]
    return sorted(actions, key=lambda action: action.priority)[:MAX_ACTIONS]


async def generate_actions(summary: dict) -> tuple[list[LLMAction], bool, str | None]:
    """Return (actions, gemini_was_used, note_for_the_user)."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return fallback_actions(summary), False, (
            "GEMINI_API_KEY is not set, so these actions were generated "
            "deterministically from the audit instead of by Gemini."
        )

    prompt = f"""You are an SEO consultant. Use ONLY the facts, URLs and numbers
in the audit JSON below. Never invent a URL, number or score, and never
recalculate the score. Return ONLY JSON in this shape:
{{"actions": [{{"priority": 1, "title": "...", "impact": "High|Medium|Low",
"effort": "High|Medium|Low", "specific_fix_this_week": "...",
"evidence_from_audit": "cite a URL or number from the audit"}}]}}
Write 3-5 actions, ordered by priority.

AUDIT JSON:
{json.dumps(summary, indent=2)}"""

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json", temperature=0.2
            ),
        )
        actions = _parse_actions(response.text or "")
        if not actions:
            raise ValueError("Gemini returned no actions")
        return actions, True, None
    except Exception as exc:  # missing key, rate limit, bad JSON: still answer
        return fallback_actions(summary), False, (
            f"Gemini was unavailable ({type(exc).__name__}), so these actions "
            "were generated deterministically from the audit."
        )
