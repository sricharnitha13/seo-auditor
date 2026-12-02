"""Shared builders for a small, fully-mocked website."""

import httpx
import pytest
import respx

BASE = "https://example.com"

GOOD_TITLE = "Example SaaS Marketing Intelligence Platform"
GOOD_DESCRIPTION = (
    "Example SaaS helps B2B marketing teams audit their website, "
    "fix SEO issues, and show up in AI search results."
)
ABOUT_TITLE = "About Example SaaS And The Team Behind It"
ABOUT_DESCRIPTION = (
    "Meet the team building Example SaaS and learn how we help "
    "marketing teams grow through better search visibility."
)


def html_page(title, description, h1, extra_body="", extra_head=""):
    meta = f'<meta name="description" content="{description}">' if description is not None else ""
    return f"""<!doctype html><html><head>
<title>{title}</title>{meta}
<link rel="canonical" href="{BASE}/">
<script type="application/ld+json">{{"@context": "https://schema.org", "@type": "Organization", "name": "Example"}}</script>
{extra_head}</head><body><h1>{h1}</h1><h2>Details</h2><p>Real server-rendered content for teams.</p>{extra_body}</body></html>"""


HOME_HTML = html_page(
    GOOD_TITLE, GOOD_DESCRIPTION, "Marketing intelligence for SaaS teams",
    extra_body=f'<a href="/about">About</a> <a href="{BASE}/about/">About slash</a>',
)
ABOUT_HTML = html_page(
    ABOUT_TITLE, ABOUT_DESCRIPTION, "About our team and mission",
    extra_body='<a href="/">Home</a>',
)


def mock_root_files(router, robots_status=200, robots_text="User-agent: *\nAllow: /\n", sitemap_status=200):
    router.get(f"{BASE}/robots.txt").mock(
        return_value=httpx.Response(robots_status, text=robots_text, headers={"Content-Type": "text/plain"})
    )
    router.get(f"{BASE}/sitemap.xml").mock(return_value=httpx.Response(sitemap_status, text="<urlset/>"))
    router.get(f"{BASE}/llms.txt").mock(return_value=httpx.Response(404, text="not found"))
    return router


def mock_good_site(router):
    router.get(f"{BASE}/").mock(
        return_value=httpx.Response(200, html=HOME_HTML, headers={"Content-Type": "text/html"})
    )
    router.get(f"{BASE}/about").mock(
        return_value=httpx.Response(200, html=ABOUT_HTML, headers={"Content-Type": "text/html"})
    )
    return mock_root_files(router)


@pytest.fixture
def no_gemini_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture
def router():
    with respx.mock(assert_all_called=False) as mock_router:
        yield mock_router
