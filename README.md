# AI Marketing Intelligence Assistant

A single-page tool that audits any website's SEO and AI-search readiness,
then turns the findings into a short, prioritized fix list.

**The one design rule that matters:** every number is computed in Python
from crawled HTML. The LLM (Google Gemini) only *writes words about the
finished numbers* — it never sees raw HTML and never touches a score.

## How it works

```
URL ─> crawler.py   BFS crawl, URL normalization, link checking, robots/sitemap/llms.txt
    ─> analyzer.py  HTML ─> facts ─> 5 metrics
    ─> scorer.py    plain formulas ─> 0-100 score + grade
    ─> llm_advisor.py  audit JSON only ─> Gemini ─> 3-5 prioritized actions
    ─> main.py      FastAPI: POST /api/audit, GET /health, dashboard at /
```

| File | Job, in one line |
|---|---|
| `app/crawler.py` | Async BFS crawl (httpx), deduplicated link checks, SPA-shell detection |
| `app/analyzer.py` | Extracts per-page facts with BeautifulSoup, builds the 5 metrics |
| `app/scorer.py` | The scoring formulas below — nothing else lives here |
| `app/llm_advisor.py` | Gemini prompt + JSON parsing + deterministic fallback actions |
| `app/models.py` | Pydantic schemas shared by all of the above |
| `app/main.py` | API wiring and URL validation |

## The 5 metrics (deterministic, 0-100 total)

| # | Metric | Points | Rule |
|---|---|---|---|
| 1 | Title & Meta Description | 25 | Per page: title 30-60 chars, description 70-160 chars, no duplicates. `25 * passing / total` |
| 2 | Broken Internal Links | 25 | `max(0, 25 - 5 * broken_count)`, each with `source_page`, `broken_url`, `status_code` |
| 3 | Heading Hierarchy & H1 | 15 | Per page: exactly one H1 (10-70 chars), no skipped levels (`h1 -> h3`). `15 * passing / total` |
| 4 | Structured Data (JSON-LD) | 15 | Valid Schema.org JSON-LD per page (types extracted). `15 * pages_with_schema / total`; pass at >= 80% |
| 5 | AI Search & Indexability | 20 | 5 pts each: canonical on >= 80% of pages, zero `noindex`, robots.txt doesn't blanket-block Googlebot/GPTBot/OAI-SearchBot/PerplexityBot/ClaudeBot, and sitemap.xml or llms.txt returns 200 |

Grades: A >= 90, B >= 75, C >= 60, D >= 40, else F.

## Crawler resilience (the unglamorous part that makes scores trustworthy)

- URLs are normalized (fragments stripped, trailing slashes unified,
  relative links resolved with `urljoin`, same-domain only), so a page is
  never fetched twice under two spellings.
- Non-HTML links are skipped cleanly: `.pdf/.png/.jpg/.zip/.xml/...`,
  `mailto:`, `tel:`, `#anchors`, external domains.
- Link targets are grouped by URL and checked **once** (HEAD first,
  automatic GET fallback on 405/403/501), concurrently with a bounded
  semaphore — but blame is still recorded per `source_page`.
- `max_pages` is capped (default 15, max 30), every request has a 10s
  timeout and a realistic browser User-Agent.
- A page that looks like an empty JS app shell
  (`<div id="root"></div>` + almost no text) produces an explicit
  `spa_warning` instead of silently false "missing title" zeros.
- Redirect loops and timeouts on a link are reported as broken
  (`status_code: null`) instead of crashing the audit.

## LLM grounding

Gemini receives **only** `build_audit_summary()` output: URLs, metric
scores, summaries and findings. It must return JSON actions with
`priority`, `title`, `impact`, `effort`, `specific_fix_this_week` and
`evidence_from_audit` citing real URLs/numbers from the crawl.

No `GEMINI_API_KEY`, a rate limit, or malformed Gemini JSON never breaks
an audit: the advisor falls back to deterministic actions built from the
same summary, and the response says so (`llm_available: false`).

## Run it

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # optional: add GEMINI_API_KEY for Gemini-written actions
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and paste a URL.

API:

```http
POST /api/audit
{"url": "https://example.com", "max_pages": 15}

GET /health
```

Errors: `422` for a malformed request body, `400` for a non-http(s) or
host-less URL, `502` when the target site can't be reached.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q   # 29 passed
```

Everything is mocked with `respx` — no test touches the network. Covered:
full valid audit, invalid URLs (`not-a-url`, `ftp://`, empty), unreachable
host -> 502, broken links with exact source attribution, title/meta
boundary lengths (29/30/60/61, missing meta), HEAD-405 -> GET fallback,
non-HTML/`mailto:`/`#anchor` links, redirect loops, SPA shells, duplicate
titles, robots.txt AI-bot blocks, and Gemini missing/failing while the
deterministic audit still returns intact.

## Live audit example: posthog.com (2 Dec 2026)

Real run, `max_pages: 5`, no Gemini key (so actions are the deterministic
fallback — the audit itself is identical either way):

| Metric | Score | Finding |
|---|---|---|
| Title & Meta Description | 20/25 | 4/5 pages pass |
| Broken Internal Links | 25/25 | 0 broken links found |
| Heading Hierarchy & H1 | 6/15 | Only 2/5 pages have exactly one clean H1 |
| Structured Data (JSON-LD) | 6/15 | Only 2/5 pages carry valid JSON-LD (`Organization`, `SoftwareApplication`, `FAQPage`) |
| AI Search & Indexability | 20/20 | Canonical everywhere, no `noindex`, robots.txt open to AI bots, both `sitemap.xml` and `llms.txt` live |
| **Overall** | **77/100 (B)** | Pages crawled: `/`, `/pricing`, `/mcp`, `/self-driving`, `/docs` |

The interesting story: PostHog is fully ready to be *found* by AI search
(perfect indexability, llms.txt included), but its per-page *semantics*
lag — most product pages would chunk poorly for an LLM because of
heading structure, and wouldn't earn rich results without JSON-LD.
That fix order (headings -> schema -> the one title/meta page) is
exactly what the action list returned.

## Known limits

- Server-rendered HTML only: JS-heavy SPAs get the warning banner, not a
  browser render (deliberate — keeps the audit fast and honest).
- One domain per audit; subdomains count as external links.
