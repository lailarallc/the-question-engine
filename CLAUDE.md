# The Question Engine — Project Context for Claude

## What this project is

Thirteen questions a specialty food CEO asks, each answered by a rules-based verdict computed live from the Cinderhaven Data Platform marts. Two more, q05 and q06, are stubs (503) shown as links to their full tools, outside the count. Each verdict also has a pre-rendered one-page PDF. Live at https://ask.lailarallc.com (Fly app `ask-cinderhaven`).

## Tier

Heavy (portfolio front door, maintained > 3 months).

## Stack and tools

- Python 3.13, FastAPI + uvicorn, SQLAlchemy + psycopg2, PyYAML (`requirements.txt`)
- Frontend: static HTML/CSS/JS + D3 in `frontend/`, served by the same app
- One-pagers: Quarto template `quarto/_template.qmd`, rendered by `scripts/render_pdfs.py` into `static/pdfs/`
- Deploy: `.github/workflows/fly-deploy.yml` deploys every push to `main`
- CI: `canonical-drift.yml` (retired-figure gate), `tests.yml` (pytest)
- Secrets: pre-commit + gitleaks via `scripts/git-hooks/pre-commit`

## Layout

- `engine/questions/qNN_*.py` — one module per question; `q01` is the reference pattern
- `config/thresholds.yaml` — every rule threshold; `config/pdfs.yaml` — withheld (stale) PDFs
- `api/routers/` — `/api/questions`, `/api/verdict/{id}` (cached 1 hour), `/api/pdf/{id}`
- `db/connection.py` — the only database path; applies role labels (`engine/labels.py`)
- `reference/` — vendored canon (`canonical_values.json`, `supersedes.txt`) and the role-label map (`retailer_display_labels.json`)

## Project files

PLAN.md (arc + Improvement History), HANDOFF.md (session state), DECISIONS.md, FAILURES.md. Read PLAN.md and HANDOFF.md at session start.

## Run and test

- `make test` (= `pytest tests/ -v`). No test needs a database; every query is mocked.
- `python scripts/check_canonical_drift.py` — must print "clean".
- `make dev` serves on :8000 but needs `DATABASE_URL` to compute verdicts.

## Rules

- **Database safety.** The untracked `.env` sets `DATABASE_URL` to `localhost:5432`, which may be a tunnel to PRODUCTION, and `db/connection.py` loads it with python-dotenv. Clearing env vars is not enough. Never copy `.env` into a worktree. Run tests with no tunnel open. Renders and diagnosis follow DECISIONS 2026-09-24 (tunnel on 15432, `DATABASE_URL` set in one process only).
- Never weaken `scripts/prod_guard.py` (vendored from fleet-ops).
- This repo writes nothing to the warehouse (DECISIONS 2026-11-30).
- **Canon.** Never edit the vendored canon files in `reference/`; re-vendor from the platform. A verdict figure defined in `canonical_values.json` uses the canonical computation. Changing a published figure is the owner's call.
- **Role labels.** No real retailer or distributor name reaches a verdict, key number, chart, README or PDF (DECISIONS 2026-11-16, 2026-11-17).
- **Sourced claims only.** No claim about buyers, retailers or timing without a dated source on the page (DECISIONS 2026-12-06).
- **PDFs.** A copy change to a verdict makes its PDF stale: re-render it, or add its id to `config/pdfs.yaml` `withheld`.
- Voice v3: read lailara-blog-engine\docs\voice-guide.md and its
  specimens before writing any copy a visitor can see. A working
  consultant showing a peer her work and inviting them to check it.
  Clear, direct, warm. Never sarcastic, never stuffy.
  No marketing words, no em or en dashes in visitor-facing copy.
