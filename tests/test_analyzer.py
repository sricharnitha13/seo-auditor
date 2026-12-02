"""Unit tests for the deterministic analyzer and scorer (no HTTP)."""

import pytest

from app.analyzer import (
    analyze_headings,
    analyze_indexability,
    analyze_schema,
    analyze_title_meta,
    blocked_bots_in_robots,
    extract_facts,
)
from app.crawler import CrawledPage, RootFile
from app.scorer import broken_links_score, grade_for_score


def page(html, url="https://example.com/"):
    return extract_facts(CrawledPage(url=url, status_code=200, html=html))


def simple_page(title, description, body="<h1>A perfectly good heading</h1>"):
    meta = f'<meta name="description" content="{description}">' if description is not None else ""
    return page(f"<html><head><title>{title}</title>{meta}</head><body>{body}</body></html>")


@pytest.mark.parametrize(
    "title_length, description_length, should_pass",
    [(29, 100, False), (30, 100, True), (60, 100, True), (61, 100, False), (40, None, False)],
)
def test_title_and_meta_boundary_lengths(title_length, description_length, should_pass):
    description = "D" * description_length if description_length is not None else None
    facts = simple_page("T" * title_length, description)
    metric = analyze_title_meta([facts])
    assert (metric.score == 25.0) is should_pass
    assert metric.passed is should_pass


def test_duplicate_titles_are_flagged_and_fail():
    facts = [
        simple_page("T" * 40, "D" * 100),
        simple_page("T" * 40, "E" * 100),
    ]
    facts[1].url = "https://example.com/other"
    metric = analyze_title_meta(facts)
    assert metric.details["duplicate_titles"] == ["T" * 40]
    assert metric.score == 0.0


def test_skipped_heading_level_fails():
    facts = simple_page("T" * 40, "D" * 100, body="<h1>A perfectly good heading</h1><h3>Jumped</h3>")
    metric = analyze_headings([facts])
    assert metric.passed is False
    assert metric.details["pages"][0]["skipped_levels"] == ["h1 -> h3"]


def test_multiple_h1_fails():
    facts = simple_page("T" * 40, "D" * 100, body="<h1>First good heading here</h1><h1>Second heading here</h1>")
    metric = analyze_headings([facts])
    assert metric.score == 0.0


def test_invalid_jsonld_does_not_count_as_schema():
    facts = page(
        '<html><head><title>x</title>'
        '<script type="application/ld+json">{not json</script></head><body></body></html>'
    )
    assert facts.has_valid_jsonld is False
    assert facts.invalid_jsonld_blocks == 1
    assert analyze_schema([facts]).score == 0.0


def test_robots_blanket_blocking_ai_bots_is_detected():
    robots = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    assert blocked_bots_in_robots(robots) == ["GPTBot"]
    assert blocked_bots_in_robots("User-agent: *\nDisallow: /\n") == [
        "Googlebot", "GPTBot", "OAI-SearchBot", "PerplexityBot", "ClaudeBot",
    ]


def test_indexability_blocks_score_when_robots_blocks_bots():
    facts = simple_page("T" * 40, "D" * 100)
    root_files = {
        "robots.txt": RootFile(url="https://example.com/robots.txt", status_code=200,
                               text="User-agent: *\nDisallow: /\n"),
        "sitemap.xml": RootFile(url="https://example.com/sitemap.xml", status_code=200),
        "llms.txt": RootFile(url="https://example.com/llms.txt", status_code=404),
    }
    metric = analyze_indexability([facts], root_files)
    assert metric.details["blocked_bots"]
    assert metric.score == 10.0  # canonical missing (0) + noindex ok (5) + robots (0) + sitemap (5)
    assert metric.passed is False


def test_scorer_formulas_are_transparent():
    assert broken_links_score(0) == 25.0
    assert broken_links_score(3) == 10.0
    assert broken_links_score(99) == 0.0
    assert grade_for_score(95) == "A"
    assert grade_for_score(10) == "F"
