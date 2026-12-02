# AI Usage

## Tools used

- **Cursor (AI coding assistant)** — scaffolding, implementation of the crawler/analyzer/scorer/advisor/API/UI, test writing, live-audit runs, and these docs. All code was reviewed, run, and tested locally before each commit.
- **Google Gemini (`gemini-2.5-flash`)** — only inside the finished product (`app/llm_advisor.py`), where it receives the structured audit JSON and returns prioritized actions. It is not a development dependency and never computes a score.
- **GitHub CLI (`gh`)** — account switching to `sricharnitha13`, repository creation, and push. Authentication was done by the user in the browser; no credentials were shared with the AI.

## Where AI was wrong, and how it was caught

1. **Sequential link checking made the first live PostHog audit unusable.** The initial crawler checked every unique internal link one at a time. PostHog pages link to hundreds of URLs, so the first live run exceeded 180 seconds and was aborted — the mocked tests had too few links to expose this. Caught by running against a real site. Fixed in commit `cef60f6` by checking unique targets concurrently with a bounded `asyncio.Semaphore(10)` (still one request per unique URL, still per-source blame), then re-running the full suite (29 passed) and the live audit.
2. **A wrong test expectation for URL normalization.** The generated test asserted that resolving `other` against `https://example.com/about/` should give `/other`. Pytest failed: `urljoin` correctly resolves relative to the base path, giving `/about/other`. The test — not the crawler — was wrong, and was corrected with a comment explaining the semantics. Caught because the suite is run after every change, not just written.
3. **(Process) The first GitHub login attempts were misdirected.** The assistant initially tried `gh auth login` inside its own non-interactive shell, which could not open a browser and aborted; the device flow then returned HTTP 502. Verified state (`gh auth status`) showed the old account was still active, so work paused until the user completed authentication in a real terminal/browser and `sricharnitha13` was confirmed active. Lesson recorded: verify identity from tool output, not from a user's "done".

## Manually verified without AI

The deterministic scoring in `app/scorer.py` was checked by hand against the assignment brief: each formula was recomputed independently for the live PostHog audit (`25 × 6/15 = 10` for title/meta, `25 − 5 × 2 = 15` for broken links, `15 × 3/15 = 3` for headings, `15 × 2/15 = 2` for schema, `4 × 5 = 20` for indexability, total 50/100, grade D), and the pass/fail boundary rules (title 29/30/60/61 chars, meta 70–160, H1 exactly one at 10–70 chars, schema pass at ≥80%) were confirmed line-by-line against the brief and are locked in by parametrized tests.

## With one more day

- Add an optional Playwright mode for SPA sites instead of only warning about them.
- Respect `robots.txt` `Disallow`/`Crawl-delay` in the crawler, and persist audits in SQLite for score-over-time diffs.
- Add golden-file tests against saved real-world HTML snapshots (a PostHog page, an SPA shell), plus per-URL crawl-delay/backoff and a small results-history page in the UI.
