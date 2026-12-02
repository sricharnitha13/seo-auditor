"""FastAPI entry point.

Flow for POST /api/audit (note where the LLM sits -- last, words only):
  validate URL -> crawl (crawler.py) -> score in Python (analyzer/scorer)
  -> ask Gemini for actions over the finished JSON (llm_advisor.py)
"""

import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import scorer
from app.analyzer import build_metrics
from app.crawler import CrawlError, SiteCrawler
from app.llm_advisor import build_audit_summary, generate_actions
from app.models import AuditRequest, AuditResult, HealthResponse

load_dotenv()

STATIC_DIR = Path(__file__).parent / "static"
app = FastAPI(title="AI Marketing Intelligence Assistant")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def validate_audit_url(raw_url: str) -> str:
    """Reject anything that is not an http(s) URL with a real host (-> 400)."""
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")
    if not parsed.hostname or "." not in parsed.hostname or " " in parsed.hostname:
        raise HTTPException(status_code=400, detail=f"Invalid URL: {raw_url!r}")
    return url


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="seo-auditor",
        llm_configured=bool(os.getenv("GEMINI_API_KEY")),
    )


@app.post("/api/audit", response_model=AuditResult)
async def audit(request: AuditRequest) -> AuditResult:
    url = validate_audit_url(request.url)
    try:
        crawl = await SiteCrawler().crawl(url, max_pages=request.max_pages)
    except CrawlError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    metrics = build_metrics(crawl)
    overall = scorer.overall_score([metric.score for metric in metrics])
    result = AuditResult(
        url=url,
        final_url=crawl.final_url,
        pages_crawled=len(crawl.pages),
        pages=[page.url for page in crawl.pages],
        overall_score=overall,
        grade=scorer.grade_for_score(overall),
        metrics=metrics,
        broken_links=crawl.broken_links,
        spa_warning=crawl.spa_warning,
        warnings=crawl.warnings,
    )
    actions, llm_available, llm_note = await generate_actions(build_audit_summary(result))
    result.llm_actions = actions
    result.llm_available = llm_available
    result.llm_note = llm_note
    return result
