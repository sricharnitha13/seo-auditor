"""End-to-end API tests. All HTTP is mocked with respx -- no network."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import BASE, HOME_HTML, html_page, mock_good_site, mock_root_files

client = TestClient(app)


def test_valid_full_audit_returns_all_metrics_and_perfect_score(router, no_gemini_key):
    mock_good_site(router)
    response = client.post("/api/audit", json={"url": BASE, "max_pages": 15})

    assert response.status_code == 200
    data = response.json()
    assert data["pages_crawled"] == 2
    assert [m["key"] for m in data["metrics"]] == [
        "title_meta", "broken_links", "headings", "structured_data", "indexability",
    ]
    assert data["overall_score"] == 100.0
    assert data["grade"] == "A"
    assert data["broken_links"] == []
    assert data["spa_warning"] is None


@pytest.mark.parametrize("bad_url", ["not-a-url", "ftp://bad.com", ""])
def test_invalid_url_formats_return_422_or_400(bad_url):
    response = client.post("/api/audit", json={"url": bad_url})
    assert response.status_code in {400, 422}


def test_max_pages_above_cap_is_422():
    response = client.post("/api/audit", json={"url": BASE, "max_pages": 31})
    assert response.status_code == 422


def test_unreachable_host_returns_clean_502(router, no_gemini_key):
    router.get("https://down.example.com/").mock(side_effect=httpx.ConnectTimeout("timed out"))
    response = client.post("/api/audit", json={"url": "https://down.example.com"})
    assert response.status_code == 502
    assert "down.example.com" in response.json()["detail"]


def test_broken_internal_links_report_exact_source_page(router, no_gemini_key):
    home = html_page(
        "Example SaaS Marketing Intelligence Platform",
        "Example SaaS helps B2B marketing teams audit their website, fix SEO issues, and show up in AI search results.",
        "Marketing intelligence for SaaS teams",
        extra_body='<a href="/about">About</a> <a href="/missing">Gone</a> <a href="/error">Boom</a>',
    )
    router.get(f"{BASE}/").mock(return_value=httpx.Response(200, html=home, headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/about").mock(return_value=httpx.Response(
        200, html=html_page("About Example SaaS And The Team Behind It",
                            "Meet the team building Example SaaS and learn how we help marketing teams grow through better search visibility.",
                            "About our team and mission"),
        headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/missing").mock(return_value=httpx.Response(404, html="<h1>404</h1>", headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/error").mock(return_value=httpx.Response(500, html="<h1>500</h1>", headers={"Content-Type": "text/html"}))
    mock_root_files(router)

    response = client.post("/api/audit", json={"url": BASE})
    assert response.status_code == 200
    broken = {(b["broken_url"], b["status_code"], b["source_page"]) for b in response.json()["broken_links"]}
    assert broken == {
        (f"{BASE}/missing", 404, f"{BASE}/"),
        (f"{BASE}/error", 500, f"{BASE}/"),
    }
    broken_metric = next(m for m in response.json()["metrics"] if m["key"] == "broken_links")
    assert broken_metric["score"] == 15.0  # 25 - 5 * 2 broken links


def test_llm_missing_key_still_returns_full_deterministic_audit(router, no_gemini_key):
    mock_good_site(router)
    response = client.post("/api/audit", json={"url": BASE})
    data = response.json()
    assert response.status_code == 200
    assert data["overall_score"] == 100.0
    assert len(data["metrics"]) == 5
    assert data["llm_available"] is False
    assert data["llm_actions"], "fallback actions should still be returned"
    assert "GEMINI_API_KEY" in data["llm_note"]


def test_llm_api_failure_still_returns_full_audit(router, monkeypatch):
    import google.genai as genai

    mock_good_site(router)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")

    def exploding_client(api_key):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(genai, "Client", exploding_client)
    response = client.post("/api/audit", json={"url": BASE})
    data = response.json()
    assert response.status_code == 200
    assert data["overall_score"] == 100.0
    assert data["llm_available"] is False
    assert data["llm_actions"]


def test_spa_shell_site_surfaces_warning(router, no_gemini_key):
    spa_html = ('<!doctype html><html><head><title>App</title></head><body>'
                '<div id="root"></div><script src="/app.js"></script></body></html>')
    router.get(f"{BASE}/").mock(return_value=httpx.Response(200, html=spa_html, headers={"Content-Type": "text/html"}))
    mock_root_files(router)

    response = client.post("/api/audit", json={"url": BASE})
    assert response.status_code == 200
    assert response.json()["spa_warning"] is not None
    assert "SPA" in response.json()["spa_warning"]


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
