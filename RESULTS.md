# Live Audit Results — posthog.com

## Run metadata

| Field | Value |
|---|---|
| Site audited | https://posthog.com |
| Date | 2 December 2026 |
| Endpoint | `POST /api/audit` with `{"url": "https://posthog.com", "max_pages": 15}` |
| Pages crawled | 15 (default crawl cap) |
| Overall score | **50.0 / 100 — Grade D** |
| LLM advisor | Gemini `gemini-2.5-flash`, `llm_available: true` (real Gemini actions, not fallback) |
| SPA warning | None — pages are server-rendered |
| Deterministic audit commit | `54cf2d2` (scores computed in Python; see note at the end) |

## Why posthog.com was chosen

- **Real B2B SaaS product site.** PostHog sells product analytics, session replay, feature flags, experiments and a CDP to engineering/product teams — a genuine commercial product, not a demo or docs-only site.
- **Server-rendered HTML.** Pages return real content without executing JavaScript, so a deterministic HTML audit is meaningful and no SPA warning is triggered.
- **Live `llms.txt`.** Both `/sitemap.xml` and `/llms.txt` return HTTP 200, making it a useful test of the AI-search/indexability metric rather than a site that fails every discovery check.
- **Genuine heading/schema gaps.** The site is highly polished, yet only 3 of 15 pages pass the heading rule and only 2 carry JSON-LD. It therefore produces real, defensible findings instead of an uninformative 100/100 or 0/100.

## Score breakdown

| # | Metric | Score | Result | Evidence summary |
|---|---|---:|---|---|
| 1 | Title & Meta Description | 10.0 / 25 | Fail | 6/15 pages pass title 30–60 chars, description 70–160 chars, and uniqueness checks |
| 2 | Broken Internal Links | 15.0 / 25 | Fail | 2 broken internal links: `25 − 5 × 2 = 15` |
| 3 | Heading Hierarchy & H1 Uniqueness | 3.0 / 15 | Fail | 3/15 pages have exactly one good H1 and no skipped heading levels |
| 4 | Structured Data (Schema.org JSON-LD) | 2.0 / 15 | Fail | 2/15 pages have valid JSON-LD: `FAQPage`, `Organization`, `SoftwareApplication` |
| 5 | AI Search & Indexability Readiness | 20.0 / 20 | Pass | Canonical on 15/15, 0 `noindex`, robots.txt open to key search/AI bots, sitemap and llms.txt live |
|  | **Overall** | **50.0 / 100** | **Grade D** | `10 + 15 + 3 + 2 + 20 = 50` |

The pattern is clear: PostHog is fully ready to be **discovered** by search and AI crawlers (metric 5 is perfect), but most crawled pages are weak on **semantic structure** (headings, schema) and metadata depth. At 5 pages the earlier README sample scored 77 because it only reached the polished marketing pages; the default 15-page crawl reaches docs, handbook, merch and utility pages, where the gaps are.

## Full structured audit report

### Pages crawled (15)

`https://posthog.com/`, `/pricing`, `/mcp`, `/self-driving`, `/docs`, `/demo`, `/talk-to-a-human`, `/about`, `/changelog`, `/handbook`, `/merch`, `/careers`, `/trash`, `/data-pipelines/sources`, `/product-analytics` (all on posthog.com).

### Metric 1 — Title & Meta Description (10/25)

Passing (6): `/`, `/pricing`, `/mcp`, `/self-driving`, `/talk-to-a-human`, `/product-analytics`.

| Page | Issue found |
|---|---|
| `/docs` | Title 12 chars (want 30–60); description 163 chars (want 70–160); duplicate description |
| `/demo` | Title 14 chars; duplicate description |
| `/about` | Title 13 chars; description 17 chars |
| `/changelog` | Title 19 chars |
| `/handbook` | Title 18 chars; description 163 chars; duplicate description |
| `/merch` | Title 15 chars; description 163 chars; duplicate description |
| `/careers` | Title 17 chars |
| `/trash` | Title 15 chars; duplicate description |
| `/data-pipelines/sources` | Description 163 chars; duplicate description |

Duplicate meta descriptions across pages (verbatim from the crawl):

1. “The single platform for engineers to analyze, test, observe, and deploy new features. Product analytics, session replay, feature flags, experiments, CDP, and more.”
2. “PostHog is the only developer platform built to natively work with Session Replay, Feature Flags, Experiments, and Surveys.”

Duplicate titles: none.

### Metric 2 — Broken Internal Links (15/25)

| Source page | Broken URL | Status |
|---|---|---:|
| https://posthog.com/changelog | https://posthog.com/docs/survey | 404 |
| https://posthog.com/trash | https://posthog.com/long-term-contract-template | 404 |

Score formula applied: `max(0, 25 − 5 × 2) = 15`.

### Metric 3 — Heading Hierarchy & H1 Uniqueness (3/15)

Passing (3): `/pricing`, `/docs`, `/talk-to-a-human`.

| Page | H1 count | Issue found |
|---|---:|---|
| `/` | 1 | Skipped level `h1 -> h3` |
| `/mcp` | 1 | Skipped level `h1 -> h3` |
| `/self-driving` | 1 | Skipped level `h1 -> h3` |
| `/demo` | 1 | H1 is 4 chars (want 10–70) |
| `/about` | 1 | Skipped level `h1 -> h3` |
| `/changelog` | 0 | No `<h1>` |
| `/handbook` | 1 | Skipped level `h1 -> h4` |
| `/merch` | 1 | Skipped level `h1 -> h3` |
| `/careers` | 1 | Skipped levels `h1 -> h3`, `h2 -> h4`, `h2 -> h5` (×4) |
| `/trash` | 0 | No `<h1>` |
| `/data-pipelines/sources` | 1 | Skipped level `h1 -> h3` |
| `/product-analytics` | 1 | Skipped level `h1 -> h3` |

### Metric 4 — Structured Data / Schema.org JSON-LD (2/15)

| Page | Valid JSON-LD | Types |
|---|---|---|
| `/` | Yes | `SoftwareApplication`, `Organization` |
| `/mcp` | Yes | `SoftwareApplication`, `Organization`, `FAQPage` |
| Other 13 pages | No | — (0 invalid JSON blocks; schema is absent, not malformed) |

### Metric 5 — AI Search & Indexability Readiness (20/20)

| Sub-check | Points | Evidence |
|---|---:|---|
| Canonical present on ≥80% of pages | 5/5 | 15/15 pages have a canonical tag |
| No accidental `noindex` | 5/5 | 0 pages have a `noindex` meta tag |
| robots.txt open to key search/AI bots | 5/5 | robots.txt HTTP 200; `Googlebot`, `GPTBot`, `OAI-SearchBot`, `PerplexityBot`, `ClaudeBot` not blanket-blocked |
| Sitemap or llms.txt present | 5/5 | `sitemap.xml = 200`, `llms.txt = 200` |

## Gemini prioritized action list

Returned by Gemini (`llm_available: true`), grounded only in the structured audit above. Every URL and number below appears in the crawl.

| # | Priority action (Gemini) | Impact / Effort | Specific fix this week | Evidence from audit |
|---|---|---|---|---|
| 1 | Fix Broken Internal Links | High / Low | Update or remove the 2 broken internal links found on https://posthog.com/changelog pointing to https://posthog.com/docs/survey and on https://posthog.com/trash pointing to https://posthog.com/long-term-contract-template. | 2 broken internal link(s) found. |
| 2 | Fix Missing and Incorrect H1 Tags | High / Medium | Add exactly one H1 tag to pages currently missing them, such as https://posthog.com/changelog and https://posthog.com/trash which have 0 `<h1>` tags. | 3/15 pages have exactly one good H1 and clean heading order. |
| 3 | Optimize Title and Meta Descriptions | Medium / Medium | Update titles and meta descriptions for pages failing length checks, such as https://posthog.com/docs where the title is 12 chars and meta description is 163 chars. | 6/15 pages pass title (30–60) and description (70–160) checks. |
| 4 | Implement Valid Structured Data (JSON-LD) | Medium / High | Add valid schema types to pages lacking JSON-LD, such as https://posthog.com/pricing and https://posthog.com/docs. | 2/15 pages have valid JSON-LD (types: FAQPage, Organization, SoftwareApplication). |

## How to reproduce

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
# then POST {"url": "https://posthog.com", "max_pages": 15} to http://127.0.0.1:8000/api/audit
# or paste https://posthog.com into the dashboard at http://127.0.0.1:8000/ (Pages: 15)
```

## Transparency note on this run

The crawler, analyzer and scorer ran once and produced the deterministic 50.0/D above. The first Gemini call returned a transient `ServerError`, so the advisor correctly served its deterministic fallback; the advisor was then retried against the **identical** saved audit JSON and Gemini returned the 4 actions listed here (`llm_available: true`). No score, metric or URL changed between those attempts — only the wording layer did, which is exactly the separation the architecture is designed to guarantee.
