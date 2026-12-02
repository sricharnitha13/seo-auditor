# Decisions & Assumptions

## Key assumptions

- **Crawl cap 15 by default, 30 max.** Enough to judge a site's templates without crawling a whole domain or hammering it. Scores are depth-sensitive by design (PostHog: 77 at 5 pages, 50 at 15).
- **Same-domain scope only.** Only links whose host exactly matches the start URL are followed or checked; subdomains count as external. This keeps one audit to one site's templates.
- **0–100 weights (25/25/15/15/20).** Title/meta and broken links are mandatory basics, so they carry the most weight; headings and schema are quality signals; indexability is worth 20 because AI-search discoverability is the product's differentiator.
- **HEAD first, GET fallback on 405/403/501.** HEAD is cheap, but many servers/CDNs reject it for healthy pages; only those three statuses justify a heavier GET before calling a link broken.
- **SPA = warning, not zeros.** An empty app container with under ~200 chars of text means "we cannot see this page's content server-side", which is surfaced as `spa_warning` instead of silently scoring false missing-title/headings failures.
- **One broken-link entry per (source, target) pair, one request per target.** Blame stays precise for the user, network load stays minimal.
- **No persistence, no auth, no queue.** An audit is a stateless request/response; anything more would be speculative for this scope.

## Ambiguities resolved

- **JS-rendered SPAs:** do not execute JavaScript. Server HTML is audited; probable shells are flagged. Honest and fast beats a partial browser render.
- **"Internal link":** same host after normalization (fragment stripped, trailing slash unified, relative paths resolved). Anchors, `mailto:`/`tel:`, files (`.pdf`, images, `.zip`, `.xml`), and external hosts are excluded.
- **Scoring shape:** broken links use a penalty (`25 − 5 × count`, floored at 0) because one broken link on a 3-page site and on a 300-page site are equally worth fixing; the other metrics use percentages because they describe template coverage. Mixing the two is deliberate, not inconsistent.
- **Percentages use pages actually crawled**, never pages the user asked for but the crawler could not reach.
- **LLM failure is not audit failure.** Missing key, rate limit, server error, or malformed JSON returns the full deterministic audit with fallback actions and `llm_available: false`.
- **Duplicate titles/descriptions fail the page.** Length compliance alone would let 15 identical titles "pass", which no SEO reviewer would accept.

## Three choices to revisit first

1. **Playwright rendering for SPAs** — would replace the SPA warning with a real render for JS-heavy sites, at the cost of speed, weight, and flakiness.
2. **Full robots.txt obedience** — currently we only *check* robots.txt for AI-bot blocks; we do not enforce `Disallow` paths or `Crawl-delay` for our own crawler. A production crawler should do both.
3. **Persisting audits in SQLite** — history would enable score-over-time, diffs ("this deploy broke 4 titles"), and not re-crawling unchanged sites; deliberately skipped to keep the tool stateless and explainable.
