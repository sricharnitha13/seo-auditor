"""Pydantic schemas shared by the crawler, analyzer, API, and LLM advisor.

Rule that shapes this module: the audit result contains *facts and numbers
only from the deterministic crawl*. Raw HTML never appears here, so it can
never be sent to the LLM by accident.
"""

from typing import Any

from pydantic import BaseModel, Field


class AuditRequest(BaseModel):
    """Incoming request for ``POST /api/audit``."""

    url: str = Field(min_length=1, description="Website to audit, e.g. https://example.com")
    max_pages: int = Field(default=15, ge=1, le=30)


class BrokenLink(BaseModel):
    source_page: str
    broken_url: str
    status_code: int | None = None  # None = request failed (timeout / redirect loop)


class MetricResult(BaseModel):
    """One of the 5 SEO metrics. ``score`` is always computed in Python."""

    key: str
    name: str
    score: float
    max_score: float
    passed: bool
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class LLMAction(BaseModel):
    """One prioritized recommendation. Produced by Gemini (or the fallback)."""

    priority: int
    title: str
    impact: str  # High / Medium / Low
    effort: str  # High / Medium / Low
    specific_fix_this_week: str
    evidence_from_audit: str


class AuditResult(BaseModel):
    url: str
    final_url: str
    pages_crawled: int
    pages: list[str]
    overall_score: float
    grade: str
    metrics: list[MetricResult]
    broken_links: list[BrokenLink]
    spa_warning: str | None = None
    warnings: list[str] = Field(default_factory=list)
    llm_actions: list[LLMAction] = Field(default_factory=list)
    llm_available: bool = False
    llm_note: str | None = None


class HealthResponse(BaseModel):
    status: str
    service: str
    llm_configured: bool
