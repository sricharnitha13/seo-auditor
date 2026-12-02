"""Async BFS crawler.

Responsibilities (and nothing else):
- fetch pages on one domain, up to a cap
- normalize URLs so the same page is never fetched twice
- check internal links once each (HEAD, falling back to GET)
- fetch /robots.txt, /sitemap.xml and /llms.txt
- warn when a page looks like an empty JavaScript SPA shell

It never scores anything: raw pages go to ``analyzer.py`` for that.
"""

import asyncio
import re
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from app.models import BrokenLink

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 SEO-Auditor/1.0"
)
TIMEOUT_SECONDS = 10.0
SKIP_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".zip", ".css", ".js", ".mp4", ".mp3", ".xml", ".woff", ".woff2",
}
SKIP_PREFIXES = ("mailto:", "tel:", "javascript:", "data:", "#")
HEAD_FALLBACK_STATUSES = {403, 405, 501}


class CrawlError(Exception):
    """Raised when the start URL cannot be reached at all (-> HTTP 502)."""


@dataclass
class CrawledPage:
    url: str
    status_code: int
    html: str


@dataclass
class RootFile:
    url: str
    status_code: int | None  # None = request failed
    text: str = ""


@dataclass
class CrawlResult:
    start_url: str
    final_url: str
    pages: list[CrawledPage]
    broken_links: list[BrokenLink]
    root_files: dict[str, RootFile]
    spa_warning: str | None = None
    warnings: list[str] = field(default_factory=list)


def normalize_url(base: str, href: str) -> str:
    """Resolve ``href`` against ``base`` and return a canonical URL.

    Fragments are dropped and ``/about/`` and ``/about`` become the same URL,
    which is what stops the crawler fetching the same page twice.
    """
    absolute = urljoin(base, href.strip())
    parts = urlparse(absolute)
    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"
    path = re.sub(r"/{2,}", "/", path)
    return urlunparse((parts.scheme.lower(), parts.netloc.lower(), path, "", parts.query, ""))


def is_crawlable_link(href: str) -> bool:
    """False for anchors, mailto/tel links and non-HTML assets."""
    lowered = href.strip().lower()
    if not lowered or lowered.startswith(SKIP_PREFIXES):
        return False
    path = urlparse(lowered).path
    return not any(path.endswith(ext) for ext in SKIP_EXTENSIONS)


def extract_internal_links(html: str, page_url: str, domain: str) -> list[str]:
    """Ordered, de-duplicated internal links found on one page."""
    soup = BeautifulSoup(html, "lxml")
    links: list[str] = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"]
        if not is_crawlable_link(href):
            continue
        url = normalize_url(page_url, href)
        if urlparse(url).netloc == domain and url not in links:
            links.append(url)
    return links


def detect_spa_shell(html: str) -> bool:
    """True for an empty ``<div id="root">``-style shell with almost no text.

    Such pages are rendered by JavaScript in a real browser, so reporting
    'no title / no headings' without this warning would be misleading.
    """
    soup = BeautifulSoup(html, "lxml")
    text_length = len(soup.get_text(separator=" ", strip=True))
    has_app_container = bool(soup.find(id=re.compile(r"^(root|app|__next)$")))
    return has_app_container and text_length < 200


async def check_url_status(client: httpx.AsyncClient, url: str) -> int | None:
    """Status for one link, checked once with HEAD, falling back to GET.

    Some servers reject HEAD (405/403/501) even for healthy pages, so those
    statuses trigger a real GET before we dare call a link broken.
    Returns None when the request itself fails (timeout, redirect loop).
    """
    try:
        response = await client.head(url)
        if response.status_code in HEAD_FALLBACK_STATUSES:
            response = await client.get(url)
        return response.status_code
    except httpx.HTTPError:
        return None


class SiteCrawler:
    def __init__(self, timeout: float = TIMEOUT_SECONDS) -> None:
        self.timeout = timeout

    async def crawl(self, start_url: str, max_pages: int = 15) -> CrawlResult:
        start = normalize_url(start_url, start_url)
        domain = urlparse(start).netloc
        origin = f"{urlparse(start).scheme}://{domain}"
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}

        async with httpx.AsyncClient(
            timeout=self.timeout, headers=headers, follow_redirects=True
        ) as client:
            pages, warnings, status_by_url, link_pairs = await self._crawl_pages(
                client, start, domain, max_pages
            )
            broken_links = await self._find_broken_links(client, link_pairs, status_by_url)
            root_files = await self._fetch_root_files(client, origin)

        spa_pages = [page.url for page in pages if detect_spa_shell(page.html)]
        spa_warning = None
        if spa_pages:
            spa_warning = (
                f"Possible JavaScript-rendered SPA shell detected on {spa_pages[0]}: "
                "the server returned very little text, so content metrics may "
                "under-report until the site is server-rendered or pre-rendered."
            )
            warnings.append(spa_warning)

        return CrawlResult(
            start_url=start_url,
            final_url=pages[0].url if pages else start,
            pages=pages,
            broken_links=broken_links,
            root_files=root_files,
            spa_warning=spa_warning,
            warnings=warnings,
        )

    async def _crawl_pages(self, client, start, domain, max_pages):
        queue: deque[str] = deque([start])
        visited = {start}
        pages: list[CrawledPage] = []
        warnings: list[str] = []
        status_by_url: dict[str, int | None] = {}
        link_pairs: list[tuple[str, str]] = []  # (source_page, linked_url)

        while queue and len(pages) < max_pages:
            url = queue.popleft()
            try:
                response = await client.get(url)
            except httpx.HTTPError as exc:
                status_by_url[url] = None
                if url == start:
                    raise CrawlError(f"Could not reach {start} ({type(exc).__name__})") from exc
                warnings.append(f"Could not fetch {url} ({type(exc).__name__})")
                continue

            status_by_url[url] = response.status_code
            if response.status_code >= 400:
                if url == start:
                    raise CrawlError(f"{start} returned HTTP {response.status_code}")
                continue
            if "text/html" not in response.headers.get("content-type", ""):
                continue

            page = CrawledPage(url=url, status_code=response.status_code, html=response.text)
            pages.append(page)
            for link in extract_internal_links(page.html, url, domain):
                if (url, link) not in link_pairs:
                    link_pairs.append((url, link))
                if link not in visited:
                    visited.add(link)
                    queue.append(link)

        if not pages:
            raise CrawlError(f"No HTML pages could be crawled at {start}")
        return pages, warnings, status_by_url, link_pairs

    async def _find_broken_links(self, client, link_pairs, status_by_url) -> list[BrokenLink]:
        # Group sources per target first, so each URL is requested only once
        # even when ten pages link to it -- but blame is kept per source page.
        sources_by_target: dict[str, list[str]] = {}
        for source, target in link_pairs:
            sources_by_target.setdefault(target, []).append(source)

        # Check the not-yet-crawled targets concurrently (max 10 at a time):
        # real sites link to hundreds of URLs, one-by-one would take minutes.
        to_check = [target for target in sources_by_target if target not in status_by_url]
        semaphore = asyncio.Semaphore(10)

        async def check(target: str) -> None:
            async with semaphore:
                status_by_url[target] = await check_url_status(client, target)

        await asyncio.gather(*(check(target) for target in to_check))

        broken: list[BrokenLink] = []
        for target, sources in sources_by_target.items():
            status = status_by_url[target]
            if status is None or status >= 400:
                for source in sources:
                    broken.append(BrokenLink(source_page=source, broken_url=target, status_code=status))
        return broken

    async def _fetch_root_files(self, client, origin) -> dict[str, RootFile]:
        root_files: dict[str, RootFile] = {}
        for name in ("robots.txt", "sitemap.xml", "llms.txt"):
            url = f"{origin}/{name}"
            try:
                response = await client.get(url)
                text = response.text if name == "robots.txt" else ""
                root_files[name] = RootFile(url=url, status_code=response.status_code, text=text)
            except Exception:  # unreachable root file is a finding, not a crash
                root_files[name] = RootFile(url=url, status_code=None)
        return root_files
