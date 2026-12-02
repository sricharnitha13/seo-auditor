"""Deterministic analyzer: crawled HTML in, 5 scored metrics out.

No network, no LLM, no randomness -- the same HTML always produces the
same numbers, which is exactly what makes the scores explainable.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

from app import scorer
from app.crawler import CrawledPage, CrawlResult, RootFile
from app.models import BrokenLink, MetricResult

SEARCH_AND_AI_BOTS = ["Googlebot", "GPTBot", "OAI-SearchBot", "PerplexityBot", "ClaudeBot"]


@dataclass
class PageFacts:
    """Everything the metrics need from one page, extracted once."""

    url: str
    title: str = ""
    description: str = ""
    h1_texts: list[str] = field(default_factory=list)
    heading_levels: list[int] = field(default_factory=list)
    jsonld_types: list[str] = field(default_factory=list)
    has_valid_jsonld: bool = False
    invalid_jsonld_blocks: int = 0
    has_canonical: bool = False
    has_noindex: bool = False


def _meta_content(soup: BeautifulSoup, name: str) -> str:
    for tag in soup.find_all("meta"):
        if (tag.get("name") or "").lower() == name:
            return (tag.get("content") or "").strip()
    return ""


def _jsonld_types(parsed: object, types: list[str]) -> None:
    if isinstance(parsed, list):
        for item in parsed:
            _jsonld_types(item, types)
    elif isinstance(parsed, dict):
        raw_type = parsed.get("@type")
        if isinstance(raw_type, str):
            types.append(raw_type)
        elif isinstance(raw_type, list):
            types.extend(str(t) for t in raw_type)
        if "@graph" in parsed:
            _jsonld_types(parsed["@graph"], types)


def extract_facts(page: CrawledPage) -> PageFacts:
    soup = BeautifulSoup(page.html, "lxml")
    facts = PageFacts(url=page.url)

    title_tag = soup.find("title")
    facts.title = title_tag.get_text(strip=True) if title_tag else ""
    facts.description = _meta_content(soup, "description")

    headings = soup.find_all(re.compile(r"^h[1-6]$"))
    facts.heading_levels = [int(tag.name[1]) for tag in headings]
    facts.h1_texts = [tag.get_text(strip=True) for tag in headings if tag.name == "h1"]

    for block in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            parsed = json.loads(block.get_text())
        except (json.JSONDecodeError, TypeError):
            facts.invalid_jsonld_blocks += 1
            continue
        facts.has_valid_jsonld = True
        _jsonld_types(parsed, facts.jsonld_types)

    facts.has_canonical = bool(soup.find("link", rel="canonical"))
    facts.has_noindex = "noindex" in _meta_content(soup, "robots").lower()
    return facts


def analyze_title_meta(pages: list[PageFacts]) -> MetricResult:
    """25 pts: title 30-60 chars + meta description 70-160 chars, no duplicates."""
    duplicate_titles = [t for t, n in Counter(p.title for p in pages if p.title).items() if n > 1]
    duplicate_descriptions = [
        d for d, n in Counter(p.description for p in pages if p.description).items() if n > 1
    ]
    details = []
    passing = 0
    for page in pages:
        issues = []
        if not 30 <= len(page.title) <= 60:
            issues.append(f"title is {len(page.title)} chars (want 30-60)")
        if page.title in duplicate_titles:
            issues.append("duplicate title")
        if not 70 <= len(page.description) <= 160:
            issues.append(f"meta description is {len(page.description)} chars (want 70-160)")
        if page.description in duplicate_descriptions:
            issues.append("duplicate meta description")
        if not issues:
            passing += 1
        details.append({"url": page.url, "title": page.title, "issues": issues})

    return MetricResult(
        key="title_meta",
        name="Title & Meta Description",
        score=scorer.ratio_score(25, passing, len(pages)),
        max_score=25,
        passed=passing == len(pages) and len(pages) > 0,
        summary=f"{passing}/{len(pages)} pages pass title (30-60) and description (70-160) checks.",
        details={"passing_pages": passing, "total_pages": len(pages), "pages": details,
                 "duplicate_titles": duplicate_titles, "duplicate_descriptions": duplicate_descriptions},
    )


def analyze_broken_links(broken_links: list[BrokenLink]) -> MetricResult:
    """25 pts: zero broken internal links passes; -5 per broken link."""
    return MetricResult(
        key="broken_links",
        name="Broken Internal Links",
        score=scorer.broken_links_score(len(broken_links)),
        max_score=25,
        passed=len(broken_links) == 0,
        summary=f"{len(broken_links)} broken internal link(s) found.",
        details={"broken_count": len(broken_links),
                 "broken_links": [link.model_dump() for link in broken_links]},
    )


def analyze_headings(pages: list[PageFacts]) -> MetricResult:
    """15 pts: exactly one H1 (10-70 chars) and no skipped heading levels."""
    details = []
    passing = 0
    for page in pages:
        issues = []
        if len(page.h1_texts) != 1:
            issues.append(f"found {len(page.h1_texts)} <h1> tags (want exactly 1)")
        elif not 10 <= len(page.h1_texts[0]) <= 70:
            issues.append(f"H1 is {len(page.h1_texts[0])} chars (want 10-70)")
        skipped = [
            f"h{current} -> h{next_level}"
            for current, next_level in zip(page.heading_levels, page.heading_levels[1:])
            if next_level > current + 1
        ]
        if skipped:
            issues.append(f"skipped heading level(s): {', '.join(skipped)}")
        if not issues:
            passing += 1
        details.append({"url": page.url, "h1_count": len(page.h1_texts),
                        "skipped_levels": skipped, "issues": issues})

    return MetricResult(
        key="headings",
        name="Heading Hierarchy & H1 Uniqueness",
        score=scorer.ratio_score(15, passing, len(pages)),
        max_score=15,
        passed=passing == len(pages) and len(pages) > 0,
        summary=f"{passing}/{len(pages)} pages have exactly one good H1 and clean heading order.",
        details={"passing_pages": passing, "total_pages": len(pages), "pages": details},
    )


def analyze_schema(pages: list[PageFacts]) -> MetricResult:
    """15 pts: proportional to pages with valid Schema.org JSON-LD."""
    with_schema = sum(1 for page in pages if page.has_valid_jsonld)
    ratio = with_schema / len(pages) if pages else 0
    all_types = sorted({t for page in pages for t in page.jsonld_types})
    return MetricResult(
        key="structured_data",
        name="Structured Data (Schema.org JSON-LD)",
        score=scorer.ratio_score(15, with_schema, len(pages)),
        max_score=15,
        passed=ratio >= 0.8,
        summary=f"{with_schema}/{len(pages)} pages have valid JSON-LD (types: {', '.join(all_types) or 'none'}).",
        details={"pages_with_valid_jsonld": with_schema, "total_pages": len(pages),
                 "schema_types": all_types,
                 "pages": [{"url": p.url, "has_valid_jsonld": p.has_valid_jsonld,
                            "types": p.jsonld_types, "invalid_blocks": p.invalid_jsonld_blocks}
                           for p in pages]},
    )


def blocked_bots_in_robots(robots_text: str) -> list[str]:
    """Bots blanket-blocked (``Disallow: /``) in robots.txt, incl. via ``*``."""
    blocked_agents: set[str] = set()
    current_agents: list[str] = []
    group_has_rules = False
    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, value = (part.strip() for part in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if group_has_rules:  # a User-agent after rules starts a new group
                current_agents, group_has_rules = [], False
            current_agents.append(value.lower())
        elif field == "disallow":
            group_has_rules = True
            if value == "/":
                blocked_agents.update(current_agents)
    return [
        bot for bot in SEARCH_AND_AI_BOTS
        if bot.lower() in blocked_agents or "*" in blocked_agents
    ]


def analyze_indexability(pages: list[PageFacts], root_files: dict[str, RootFile]) -> MetricResult:
    """20 pts: canonical (5) + no noindex (5) + AI-bot friendly robots (5) + sitemap/llms (5)."""
    total = len(pages)
    canonical_pages = sum(1 for page in pages if page.has_canonical)
    noindex_pages = sum(1 for page in pages if page.has_noindex)

    robots = root_files.get("robots.txt", RootFile(url="", status_code=None))
    blocked = blocked_bots_in_robots(robots.text) if robots.status_code == 200 else []
    robots_ok = robots.status_code == 200 and not blocked

    sitemap = root_files.get("sitemap.xml", RootFile(url="", status_code=None))
    llms = root_files.get("llms.txt", RootFile(url="", status_code=None))
    discovery_ok = sitemap.status_code == 200 or llms.status_code == 200

    checks = {
        "canonical": {"passed": total > 0 and canonical_pages / total >= 0.8,
                      "detail": f"{canonical_pages}/{total} pages have a canonical tag"},
        "noindex": {"passed": noindex_pages == 0,
                    "detail": f"{noindex_pages} page(s) have a noindex meta tag"},
        "robots_ai_bots": {"passed": robots_ok,
                           "detail": (f"robots.txt blocked bots: {', '.join(blocked)}" if blocked
                                      else f"robots.txt status {robots.status_code}, no key bots blocked")},
        "sitemap_or_llms": {"passed": discovery_ok,
                            "detail": f"sitemap.xml={sitemap.status_code}, llms.txt={llms.status_code}"},
    }
    score = sum(scorer.points_if(check["passed"], 5) for check in checks.values())
    return MetricResult(
        key="indexability",
        name="AI Search & Indexability Readiness",
        score=score,
        max_score=20,
        passed=score == 20,
        summary="; ".join(check["detail"] for check in checks.values()) + ".",
        details={"checks": checks, "blocked_bots": blocked},
    )


def build_metrics(crawl: CrawlResult) -> list[MetricResult]:
    """All 5 metrics, in report order, from one crawl."""
    facts = [extract_facts(page) for page in crawl.pages]
    return [
        analyze_title_meta(facts),
        analyze_broken_links(crawl.broken_links),
        analyze_headings(facts),
        analyze_schema(facts),
        analyze_indexability(facts, crawl.root_files),
    ]
