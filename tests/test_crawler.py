"""Crawler edge cases: HEAD fallback, non-HTML links, redirect loops, SPA."""

import httpx
import pytest

from app.crawler import SiteCrawler, check_url_status, detect_spa_shell, normalize_url
from tests.conftest import BASE, HOME_HTML, mock_root_files


def test_normalize_url_strips_fragment_and_trailing_slash():
    assert normalize_url(f"{BASE}/", "/about/#team") == f"{BASE}/about"
    assert normalize_url(f"{BASE}/about/", "other") == f"{BASE}/about/other"  # relative to /about/
    assert normalize_url(f"{BASE}/", "/") == f"{BASE}/"


async def test_head_405_falls_back_to_get(router):
    router.head(f"{BASE}/old").mock(return_value=httpx.Response(405))
    get_route = router.get(f"{BASE}/old").mock(
        return_value=httpx.Response(200, html="<html></html>", headers={"Content-Type": "text/html"})
    )
    async with httpx.AsyncClient(follow_redirects=True) as client:
        assert await check_url_status(client, f"{BASE}/old") == 200
    assert get_route.called


async def test_head_405_fallback_get_can_still_be_broken(router):
    router.head(f"{BASE}/gone").mock(return_value=httpx.Response(405))
    router.get(f"{BASE}/gone").mock(return_value=httpx.Response(404))
    async with httpx.AsyncClient(follow_redirects=True) as client:
        assert await check_url_status(client, f"{BASE}/gone") == 404


async def test_non_html_and_special_links_are_skipped(router, no_gemini_key):
    home = HOME_HTML.replace(
        "</body>",
        '<a href="/brochure.pdf">PDF</a><a href="mailto:hi@example.com">Mail</a>'
        '<a href="tel:+123">Call</a><a href="#top">Top</a>'
        '<a href="https://other.example.org/page">External</a><a href="/photo.png">Pic</a></body>',
    )
    router.get(f"{BASE}/").mock(return_value=httpx.Response(200, html=home, headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/about").mock(return_value=httpx.Response(
        200, html=HOME_HTML, headers={"Content-Type": "text/html"}))
    mock_root_files(router)

    result = await SiteCrawler().crawl(BASE, max_pages=15)
    assert [page.url for page in result.pages] == [f"{BASE}/", f"{BASE}/about"]
    assert result.broken_links == []


async def test_redirect_loop_is_reported_not_crashed(router, no_gemini_key):
    home = HOME_HTML.replace("</body>", '<a href="/loop">Loop</a></body>')
    router.get(f"{BASE}/").mock(return_value=httpx.Response(200, html=home, headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/about").mock(return_value=httpx.Response(
        200, html=HOME_HTML, headers={"Content-Type": "text/html"}))
    router.get(f"{BASE}/loop").mock(return_value=httpx.Response(302, headers={"Location": "/loop"}))
    mock_root_files(router)

    result = await SiteCrawler().crawl(BASE, max_pages=15)
    assert [page.url for page in result.pages] == [f"{BASE}/", f"{BASE}/about"]
    assert any(link.broken_url == f"{BASE}/loop" for link in result.broken_links)


def test_detect_spa_shell():
    spa = '<html><body><div id="root"></div><script src="/a.js"></script></body></html>'
    normal = '<html><body><div id="root"><h1>Welcome to our product for teams</h1>' + "<p>content</p>" * 30 + "</div></body></html>"
    assert detect_spa_shell(spa) is True
    assert detect_spa_shell(normal) is False
