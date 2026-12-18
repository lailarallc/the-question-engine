# PLAN — The Question Engine

**Tier:** Heavy (portfolio front door / capstone, maintained > 3 months)
**Status:** Phases 1–5 complete — live at ask.lailarallc.com, 13 verdicts + 13 one-pager PDFs
**Priority:** Maintenance — improvement arc 2026-12-11 done and merged (PR #15)

---

## Completion criteria

Phase 4 complete when: every non-stub registered question (currently 13; Q05/Q06 stubs excluded) renders to a one-page PDF via the parameterized Quarto template; rendering is reproducible via a single script/make target; PDFs are delivered as pre-rendered static artifacts served by the app (a `GET /api/pdf/{question_id}` endpoint returning pre-built files from `static/pdfs/`).

This project does not touch the lailara-website repo. Website surfacing and content marketing are handled through a separate process.

---

## Current focus

Maintenance. All phases complete: 13/13 verdicts pass at ask.lailarallc.com; q05/q06 are links to their full tools, outside the headline count (see Follow-ups); q12 ~40s acceptable for v1; one-pager PDFs served at /api/pdf/{id}. Re-run `make pdfs` + redeploy when canonical data or verdicts change.

---

## Follow-ups

- [x] **Go-deeper links and one-pagers** (2026-12-18): all 13 links fixed, all 13 PDFs re-rendered, nothing withheld (PRs #19, #21, #27).
- [ ] **`u19-bootstrap`:** bring it up to date with main, run the tests and drift gate, then the owner merges or retires it.
- [ ] **q05, why don't my numbers match my distributor's?** Build it from the distributor payments table (`public_marts.mart_distributor_reconciliation`, readable by the app's login), after a canon check of the $1,643,481 gap (2026-12-18: billed $23,938,529, paid $22,295,048; trade allowances $1,196,926, itemized deductions $228,133, chargebacks $184,041, timing $34,381). The EDI tool's own $4.4M counts planted test errors, so the page must say why the two differ. The headline then goes to fourteen.
- [ ] **q06, what would a recall cost me?** Build it after ingredient tracing is added to the data rebuild's scope (`cinderhaven-data-realism`, which lists recalls as "lots only"). Today no table links an ingredient or packaging lot to finished goods, and the finished-goods lots trace about 1% of retail units shipped and no distributor shipments.

---

## Improvement arc — 2026-12-11 (overdue /improve pass, branch `claude/improve-2026-12-11`)

**Goal:** Improvement pass: protect the database behind the public verdict endpoint, run the tests in CI, add the missing project CLAUDE.md.

**Why this arc, why now:** Scheduled review, overdue since 2026-10-21. No owner interview (batch run); open items from the 2026-09-23 audit and HANDOFF count as owner concerns. Still open from that audit: public POST endpoints run live SQL with no cache or limit (q12 ~40s); CI runs no tests; no project CLAUDE.md; `preflight` missing from `.PHONY`; q11 and q04 figure questions.

**Tasks:**
- [x] Cache each verdict for an hour; one computation per question at a time; bounded wait (90s) and 30s failure memory (`api/routers/verdict.py`, 8 tests in `tests/test_verdict_cache.py`)
- [x] `.github/workflows/tests.yml` runs `pytest tests/ -v` on push and PR, read-only token
- [x] Project `CLAUDE.md`
- [x] `preflight` in `.PHONY`
- [x] Code review (ce-code-review, report-only) and fixes for its findings

**Out of scope:**
- Gate `fly-deploy.yml` on the tests: changes the production deploy path; owner's call (Needs you).
- Postgres `statement_timeout` / `connect_timeout` in `db/connection.py`: changes production connection behaviour and needs a live check against q12's ~40s.
- q11 counts pre-authorization weeks as stockouts and its rule note describes a check the code does not do; q04 is labelled "distressed" with no scenario filter. Both move or relabel a published figure (Needs you), and any copy change needs a PDF re-render with DB access.
- Live app connects as the Postgres superuser: login privileges, owner-class (Needs you).
- Two gitleaks hits are placeholder URLs (`.env.example:2`, `db/connection.py:21`); an allowlist can come with the next `.gitleaks.toml` change.
- Review P3s: cached response object is shared across callers (safe while nothing mutates it); `run_verdict` has no return annotation; the concurrency tests use sleeps, not barriers; `tests.yml` runs twice on PR branch pushes (same pattern as `canonical-drift.yml`).

**Definition of done:** 45 tests pass with DB env cleared and no port open (baseline 37); drift gate clean; a second verdict request within an hour makes no query; five simultaneous requests make one; a hung computation returns 503 within `LOCK_WAIT_SECONDS`; CLAUDE.md claims checked against the repo by a reviewer.

---

## Task list

### Phase 1 — Infrastructure ✅
- [x] Scaffold project structure
- [x] FastAPI app + verdict router
- [x] BaseQuestion abstract class + registry pattern
- [x] YAML thresholds config
- [x] DB connection (read-only)
- [x] Frontend shell (HTML/CSS/JS + D3)
- [x] Quarto one-pager template
- [x] check_canonical.py release gate skeleton
- [x] Unit tests

### Phase 2 — Question implementation ✅
- [x] Q01: Should I fire my biggest customer?
- [x] Q02: Can I afford this retailer launch?
- [x] Q03: Which SKUs should die?
- [x] Q04: Where is my trade spend going? (distressed)
- [x] Q05: EDI reconciliation — STUB
- [x] Q06: Recall blast radius — STUB
- [x] Q07: Product data preflight
- [x] Q08: Weight cost
- [x] Q09: Channel profitability
- [x] Q10: Deduction recovery
- [x] Q11: Stockout cost
- [x] Q12: Forecast accuracy
- [x] Q13: OTIF exposure
- [x] Q14: Velocity decay
- [x] Q15: Cash conversion

### Phase 3 — Canonical reconciliation ✅
- [x] Populate check_canonical.py expected values from CINDERHAVEN_CANONICAL.md
- [x] Run gate and fix any drift (7/7 pass; $1.35M scope documented)
- [x] Verify: every figure shown reconciles to its source piece

### Phase 4 — One-pagers + export ✅
- [x] Quarto render pipeline per question ✓ — 2026-06-12 (`make pdfs` → scripts/render_pdfs.py; 13/13 non-stub questions render to static/pdfs/; key-numbers table + verdict detail added to template)
- [x] PDF download endpoint ✓ — 2026-06-12 (`GET /api/pdf/{question_id}`; 404 unknown/unrendered, 503 stubs; 4 tests, suite 12/12)
- [x] Bulk download gating — DECIDED 2026-06-12: no bulk endpoint in v1, individual PDFs ungated (see DECISIONS.md)

### Phase 5 — Deploy + promote
- [x] `fly deploy` → https://ask-cinderhaven.fly.dev (2026-06-11)
- [x] Smoke-test all 15 verdicts on production (13 pass, 2 stubs 503 as expected)
- [x] Custom domain: ask.lailarallc.com — live (CNAME → fly app, cert Issued 2026-06-11)
- ~~Homepage hero CTA takeover~~ — REMOVED: handled outside this project
- ~~_/work page reorganizes around the engine~~ — REMOVED: handled outside this project
- ~~LinkedIn content calendar~~ — REMOVED: handled outside this project

---

## Open questions

1. Final name: *Ask Cinderhaven* vs question-as-title
2. LLM natural-language question matching in v2? Lean pure select for v1.

---

## Out of scope (v1)

- Free-text question input / LLM interpretation
- User-uploaded data
- More than fifteen questions (thirteen answered today, two linked out)
- Any new data generation

---

## Improvement History

### 2026-09-23 — Audit (health check only)
- **Findings:** 3 critical, 5 important, 4 nice-to-have
- **Top concerns:** q13 verdict (re-rendered today) says "the ASN process is the only gap" while showing 95.8% on-time delivery against its own 98% floor, and applies the national mass retailer's $25/PO SQEP fee to every retailer's shipments. q04 shows "$0 manufacturer promo spend" because it still filters `funding_mechanism = 'manufacturer'` (the zero-row bug fixed in q02 on 2026-06-10). q15 DSO of 44 days contradicts canonical ~25.5 days; the 90-day window join averages ~45 days by construction and also drives the $6.29M working-capital figure.
- **Important:** q04 is labeled "distressed" but has no scenario filter (its $1,118,682 total is the baseline retailer backlog) and its unplanned-type substring match likely misses short_ship/spoilage; production DATABASE_URL uses the Postgres superuser behind unauthenticated POST endpoints with no caching or rate limit (q12 ~40s over 1.4M rows); fly-deploy runs on every push with no test/preflight gate and check_canonical covers only 7 figures (no DSO, q04, or q13 dollars); q11 counts pre-authorization weeks as stockouts and its rule_explanation describes a check the code does not do; HANDOFF.md header/What's-next are stale (2026-07-10, DNS/Quarto items long done) and there is no project CLAUDE.md.
- **Nice:** stale remote branch origin/client-mode-2026-08 (all 3 commits re-applied to main); orphan .claude/worktrees/lucid-tharp-ce06d6 (730K, not a registered worktree) and .dockerignore does not exclude .claude/; pytest/httpx ship in the prod image while ruff is undeclared, and `preflight` is missing from .PHONY; q13 docstring says 95% floor vs 98% in yaml, unused otif_rate, unused q12 materialize scripts.
- **Verification:** tests 15/15 pass (no DB); canonical drift gate clean; findings in q04/q13/q15 confirmed against committed static/pdfs text. Manual security/code/SQL pass replaced /security-review, /ce:review, and data-science-reviewer. No database connections made.
- **Action taken:** Audit only — no fixes this session
- **Next review:** 2026-10-21

### 2026-12-11 — Improvement pass
- **Trigger:** scheduled review (overdue since 2026-10-21), batch /improve run, no owner interview
- **What was reviewed:** workflow files, code (api, engine, db), tests, CI, dependencies, git hygiene, gitleaks history + tree; ce-code-review (correctness, testing, standards+maintainability, security+reliability, Python); data review by code reading only (no DB access)
- **What was fixed:** verdict cache with per-question lock, bounded wait and failure memory; tests CI workflow (read-only token); project CLAUDE.md; `preflight` in `.PHONY`. Tests 37 -> 45 passing.
- **Deferred:** deploy gate on tests, DB statement timeout, q11/q04 figure questions, superuser login (see arc Out of scope and HANDOFF Needs you)
- **Next review:** 2027-01-08
