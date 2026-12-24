# DECISIONS — The Question Engine

---

## 2026-12-12 - Database figures with no canon key carry a visible label

**Decision:** second half of the 2026-12-12 ruling. Adding canon keys needs Shawn's signature, so none were added. Instead every figure the reconciliation found with no canon key is labelled "Derived from the database, not canon": a dagger on its key number, a one-line legend under the key numbers (page and PDF), and a line in the method note naming every such figure on the page. The API payload carries `db_derived` per key number, `db_derived_legend` and `db_derived_note`. The list lives in `config/provenance.yaml`; `engine/provenance.py` applies it in the API and the PDF render.

**When a figure gets a canon key:** delete it from `config/provenance.yaml` and re-render that PDF.

---

## 2026-12-12 - Canon is the source of truth: seven mismatches fixed to the canon's definitions

**Ruling (Shawn, verbatim):** "Question Engine: canon is the source of truth. One PR fixing all seven mismatches to the canon's definitions (dollar-weighted win rate and retailer rates, all operational waste types, 2 of 50 kill candidates, 21 of 50 dimension errors), the q13 rounding (8.7%), the q08 pallet-fine filter, and one named 'deduction rate' with the other figure relabelled. Re-render affected PDFs. Log the verdict flips in DECISIONS. Merge when golden and drift pass. Second PR: the 39 keyless figures get canon keys or a visible 'derived from the database, not canon' label."

**Decision:** each figure is computed against the database by the canon's own definition (canonical_values.json keys, CINDERHAVEN_CANONICAL.md, canonical_gather.sql, and sku-rationalization-framework scoring v2 for q03). No canon number is typed in; only q03's cut points (bottom-quartile and median floors) live in config/thresholds.yaml, and a test pins the two that are canon keys.

**Verdict flips:**

| Q | Old verdict | New verdict | Old figures | New figures (canon) |
|---|---|---|---|---|
| q03 | "no kills" | "2 kill candidates" | 0 kill, 15 on watch (velocity < 5.0 units/wk/store AND gross margin < 15%) | 2 of 50 kill, 22 of 50 review (sku_scoring.quadrant_kill_count 2, quadrant_review_count 22) |
| q04 | "within range" | "leakage problem" | 14% unplanned (only `damaged` matched the type list), total $1,118,682 all-time | 87% operational waste ($971,431 of $1,116,468, every type except promo billback, 2023-2025; deductions.operational_waste_ex_billback.trailing_36m 971,430.88, retailer_total.trailing_36m 1,116,467.53) |
| q10 | "money left + broken process" | unchanged: "money left + broken process" | win rate 31% (1,386 won of 4,407 resolved retailer disputes, count-based) | 42% per disputed dollar ($196,695 recovered of $469,194 disputed, retailer + distributor; deductions_recovery.cross_channel_recovered_per_disputed_pct 41.92). 42% is still under the 50% floor, so the verdict does not flip. |

**Every other figure that changed:**

- q07 worst field: Dimensions 19 -> 21 errors (complete case dimensions now = length, width, height and case weight, what freight class needs; canon "21 of 50 SKUs lack complete case dimensions"). SKUs with errors stays 21 of 50, 42.0%.
- q08 realized compliance deductions $142,091 -> $287,447 (pallet fines now counted, 1,510 -> 3,068 incidents); average per incident $94 -> $94 ($94.10 -> $93.69); projected annual exposure $86,342 -> $85,967. Verdict detail follows.
- q13 late ASN rate 8.6% -> 8.7% (1,344 / 15,530 = 8.654%, rounded once). Verdict detail follows.
- q15 per-retailer deduction rates now dollar-weighted (canon by-partner All-in %): worst account 16.0% -> 15.7%; chart 16.0 / 13.6 / 13.4 / 12.1 / 11.1 / 10.1 -> 15.7 / 13.4 / 13.3 / 12.1 / 11.0 / 10.0. Headline "Avg deduction rate" 12.7% unchanged (canon payments.retailer_mean_deduction_rate 0.1274): it keeps the name "deduction rate".
- q15 chart total deductions unchanged. The regional natural grocer reads $995,924.02; the canon md's partner table says $995,924.03. The md documents a one-cent reseed shift in fct_retailer_payments deductions; the residual is that cent, not a definition gap.
- q01 relabelled, values unchanged: "deduction rate" -> "net deductions as a share of order value" (verdict, both key numbers, chart field `net_deductions_share_of_order_value`, method note). 2% and 2%.
- q03 key numbers: "On watch 15" -> "Review 22 of 50"; "Velocity floor 5.0 units/wk/store" -> "4.36 units/store/wk" (canon sku_scoring.velocity_uspw_p25); chart now lists kill and review SKUs against that floor.
- q04 total deductions $1,118,682 (all time) -> $1,116,468 (2023-2025, canon retailer_total.trailing_36m); chart by type now 2023-2025 (promo billback $145,082.20 -> $145,036.65, canon promo_billback.trailing_36m).
- q10 key number context: the partial / pending counts (1,516 / 840) are gone; it now shows dollars recovered and disputed and 6,011 disputes filed (canon disputes.cross_channel_filed).

PDFs re-rendered: q01, q03, q04, q07, q08, q10, q13, q15.

## 2026-12-12 — NEEDS-YOU #3, #4, #32 (Claude, owner-approved brief; calls for owner review)

- **q11 (#3): weeks before a store was authorized are not stockouts.** Per active authorization, stockout weeks = scan weeks ending on or after `authorized_date` minus `weeks_with_sales`, floored at 0. The arithmetic moved from SQL to Python (`authorized_weeks`) so it is unit-tested; the query returns one row per active authorization (~10K, per canon `distribution_authorized` 9,992). A week counts if its week-ending is on or after the authorization date (partial first week counts). The rule note now says what the code does; it no longer claims a per-store-week scan check. Supersedes the 2026-12-11 "No published figure moved" line for q11. **Figure not re-run:** the repo has no non-production copy of the marts. **PDF:** q11 added to `config/pdfs.yaml` `withheld` (CLAUDE.md PDFs rule); re-render with DB access, then remove it.
- **Known limit kept:** `weeks_with_sales` counts scans over all weeks, so a scan dated before authorization still reduces the count (stated in the rule note). Counting only post-authorization scans needs a scan-data join; not done.
- **q04 (#4) BLOCKED, nothing changed.** The brief asked for a scenario filter. None can exist: `public_marts.fct_retailer_deductions` has no scenario column, and the distressed deduction layer lives only in a SQLite file generated by the platform's `scripts/generate_distressed_scenario.py`, consumed only by trade-spend-data-diagnostic (CINDERHAVEN_CANONICAL "Distressed Scenario": "trade-spend-diagnostic ONLY"). Safe default: no relabel (that changes the story; `config/questions.yaml` says not to change it without the linked piece). Owner options: relabel q04 as baseline (story change), or load the distressed layer into the warehouse (platform change).
- **#32 deploy gate:** on its own branch `claude/deploy-needs-tests-2026-12-12` (from origin/main, which has no tests.yml): a `tests` job inside `fly-deploy.yml` runs the tests.yml command and `deploy` `needs: tests`, as decompose-sales-penetration and production-demand-forecast do.

---

## 2026-12-11 — Verdicts are cached for an hour, one computation per question (Claude, for owner review)

**Decision:** `POST /api/verdict/{id}` keeps each successful verdict in process memory for `VERDICT_TTL_SECONDS` (3600). A per-question lock makes simultaneous requests wait for one computation. A waiter gives up after `LOCK_WAIT_SECONDS` (90, above q12's ~40s) with the friendly 503. A failure is answered from memory for `FAILURE_TTL_SECONDS` (30) so a queue behind it does not re-run the failing query one by one.

**Why:** The endpoints are public and unauthenticated and every request ran live warehouse SQL (2026-09-23 audit). The marts change only when the platform regenerates, so an hour of staleness changes no figure. Rate limiting would need a new dependency; this needs none. Reversible: set the TTL to 0.

**Not covered:** the cache is per process (a second Fly machine computes its own copy); a platform regen shows up within an hour or on restart; no statement timeout on the query itself (deferred, see PLAN arc 2026-12-11).

---

## 2026-12-11 — Batch /improve safe defaults (Claude, for owner review)

- **CLAUDE.md created** from the repo's own HANDOFF/DECISIONS rules (batch brief, Step 1: a missing workflow file is created from the repo's pattern).
- **Tests run in CI, the deploy is not gated on them.** `tests.yml` is a separate workflow; `fly-deploy.yml` is unchanged because it is the production path. Gating it is the owner's call.
- **No published figure moved.** q11 (pre-authorization weeks counted as stockouts) and q04 ("distressed" label without a scenario filter) are left as they are and listed under Needs you.
- **Superuser DB login left alone.** Changing a login's privileges is owner-class.
- **Gitleaks placeholder hits left alone.** Both hits (`.env.example:2`, `db/connection.py:21`) are documentation placeholders, not credentials; `.gitleaks.toml` was not edited.

---

## 2026-11-17 — q07 relabelled: no real retailer name in any question title, label or verdict

**Decision:** q07's title is now "Is my product data going to break at a national mass retailer?", its short label is "Product data retailer-ready?", and its verdict says "…will fail a national mass retailer's GDSN submission." This supersedes the line "q07 keeps its question title" in the 2026-11-16 entry.

**Why:** q07 passed the owner rule (it shows no Cinderhaven dollar figure), but after the PDF rebuild it was the only place in the engine's output that still named a real retailer, beside a claim that a brand's products "will fail" that retailer's submission. Relabelling cost little and closes the last gap.

**Not covered:** source-code comments and SQL that filter on the real name in the database (e.g. q13's OTIF query) still use it. The name never reaches output without passing through `engine/labels.py`.

---

## 2026-11-16 — Verdicts show partner role labels, never real partner names

**Decision:** Every partner name leaves the database layer as its role label (`engine/labels.py`, applied in `db/connection.py:query`). The label map is vendored from lailara-website (`reference/retailer_display_labels.json`). The q13 verdict, key numbers and rule note were reworded to say "the national mass retailer". q07 keeps its question title: it carries no Cinderhaven dollar figure.

**Why:** Owner rule of 2026-11-05: a real partner name never shares a sentence, table row, chart or card with a Cinderhaven dollar figure. Five verdicts broke it.

**Not covered:** `static/pdfs/` are pre-rendered and still carry real names in q02, q13 and q15 (and possibly inside chart images elsewhere). They need `make pdfs` with database access and Quarto.

**Do not:** build a verdict string, key number or chart label from a partner name that did not pass through `engine/labels.py`. `tests/test_labels.py` covers this.

---

## 2026-09-24 — Dollar figures are per-year for a named calendar year; retailer-specific fees stay with their retailer

**Decision:** A verdict's dollar figure is an actual count for one named window: the last full calendar year of data (`EXTRACT(YEAR FROM MAX(received_date) + 1) - 1` on `fct_retailer_payments`), shared by q13 and q15, and the page names that year. A fee or threshold that belongs to one retailer (Walmart SQEP $25/PO) is applied only to that retailer; retailers whose fee is unknown are excluded and the page says so. <!-- label-ok: Walmart's published SQEP fee -->

**Why:** The rest of the portfolio states figures per year (e.g. short-ship's $298K/yr). A 3-year total next to annual figures reads as a smaller problem; dividing it by 3 is an estimate that won't survive a CFO's questions. Pricing all 6 retailers at the national mass retailer's fee overstated q13 ~12× ($100,150 vs $8,175).

**Do not:** show multi-year totals as "current run rate"; annualize by dividing a multi-year total by N; apply one retailer's fee or floor to other retailers.

---

## 2026-09-24 — Metrics defined in canonical_values.json use the canonical computation

**Decision:** When `reference/canonical_values.json` defines a metric, the question computes it the way `cinderhaven-data-platform/sql/canonical_gather.sql` does, not with a local approximation. q15 DSO = order-value-weighted (received_date − po_date), each order matched to remittances received 25–55 days after the start of its PO month (= 25.58, canonical `dso_days.trailing_36m`).

**Why:** q15's own approximation (every delivery in the prior 90 days) produced ~45 days by construction and a working-capital figure ~5× the canonical-consistent one. Matching the canonical method makes the verdict reconcile to the portfolio's source of truth.

**Do not:** reintroduce the 90-day any-delivery DSO match, or divide a multi-year total by 365.

---

## 2026-09-24 — Database access for renders and diagnosis: tunnel on 15432, scoped to one process

**Decision:** Live-DB work (render_pdfs, read-only diagnosis) uses `fly proxy 15432:5432 -a cinderhaven-db`. DATABASE_URL is set to the 15432 URL only inside that one process (python-dotenv won't override an already-set var). No pytest while a tunnel is open. Close the tunnel immediately after and confirm `netstat -ano | findstr :15432` is empty.

**Why:** A tunnel left on 5432 let a test suite in another repo query production. This repo's `.env` points at `localhost:5432`, and `POSTGRES_PASSWORD` is set machine-wide, so anything on 5432 silently becomes production.

**Do not:** run `fly proxy` on 5432; leave a tunnel open between steps; rely on clearing env vars in this repo (dotenv reloads `.env`).

---

## 2026-06-12 — No bulk PDF download in v1; individual PDFs ungated

**Decision:** v1 ships per-question PDFs only (`GET /api/pdf/{question_id}`). No zip-all/bulk endpoint. Individual PDFs are open — no email gate.

**Why:** The PDFs exist to be shared one verdict at a time; a 13-file bundle serves scrapers more than readers. Email-gating is content-marketing machinery, and PLAN.md scopes all marketing surface to a separate process outside this repo. Not building the bulk endpoint *is* the gate.

**How to apply:** If bulk export demand appears, revisit as a deliberate v2 item with the gating question decided in the website/marketing context — not added here casually. *(Logged autonomously 2026-06-12 — flag for review.)*

---

## 2026-06-10 — Rules-based verdicts, not LLM

**Decision:** Every verdict is produced by explicit Python rules with documented YAML thresholds. No LLM at the verdict layer.

**Why:** The anti-LLM positioning is the product. Transparency ("here is exactly how this verdict was reached") is what differentiates the engine from every "ask your data" product that uses an LLM. Showing the rules and being uncopyable anyway is the flex.

**How to apply:** Do not introduce LLM calls into the verdict path. A v2 feature for natural-language question *matching* (routing free-text to the fixed 15) is acceptable — but the verdict itself must always be a deterministic rule.

---

## 2026-06-10 — Exactly fifteen questions, no more

**Decision:** The question count is fixed at 15. Resist adding question #16.

**Why:** Curation is the product. The list should feel deliberate, not exhaustive. Each question was chosen because it represents a recurring CEO anxiety backed by a shipped piece.

---

## 2026-06-10 — Scenario per question is explicit and documented

**Decision:** Each question declares its scenario (baseline or distressed) in `config/questions.yaml` and in the question module. Q04 (trade spend) uses distressed; all others baseline unless documented otherwise.

**Why:** Silently mixing canonical universes is the one unforgivable bug. Every figure shown must reconcile to its source piece, and source pieces use specific scenarios.

---

## 2026-06-10 — Q05 and Q06 are stubs until upstream pieces ship

**Decision:** Q05 (EDI reconciliation) and Q06 (recall blast radius) are `is_stub=True` and return 503 from the API.

**Why:** They depend on EDI Reconciliation v2 and Recall Blast Radius, neither of which has shipped. Building them now would require inventing data or mocking figures that don't reconcile to anything — exactly the bug we can't have.

---

## 2026-06-10 — Q11–Q15 topic selection

**Decision:** Stockout cost (Q11), Forecast accuracy (Q12), OTIF exposure (Q13), Velocity decay (Q14), Cash conversion (Q15).

**Why:** All five map to existing Cinderhaven mart tables with sufficient signal. Stockout and OTIF are direct financial exposures. Forecast accuracy and velocity decay are early-warning signals buyers act on before operators notice. Cash conversion explains the most common specialty food founder complaint ("sales are up but we have no cash").

---

## 2026-06-10 — Forecast proxy for Q12

**Decision:** Use `fct_distribution.avg_weekly_units` as the standing forecast in MAPE calculation — not a dedicated forecast table (none exists in Cinderhaven).

**Why:** No `fct_forecast` table exists in `public_marts`. The distribution average is the closest analog to what a planner would use as a baseline velocity assumption.

**How to apply:** If a forecast table is ever added to Cinderhaven, update Q12 to read from it. Until then, the proxy is documented in `rule_explanation`.

---

## 2026-06-10 — Q13 uses late ASN as OTIF signal, not delivery lateness

**Decision:** Q13 measures `asn_sent_late` rate, not `is_on_time` rate. Exposure = national mass retailer late ASNs in the last full calendar year × $25/PO (2025: 327 × $25 = $8,175).

**Correction (2026-09-23):** Originally $200/incident ($801,200). $200 is the national mass retailer's SQEP DSDC/pharmacy "ASN Not Downloaded" fee, not Late ASN; SQEP Phase 1 charges a flat $25/PO for all other ASN defects, including Late ASN.

**Correction (2026-09-24):** The 09-23 figure ($100,150 = 4,006 × $25) applied the national mass retailer's fee to late ASNs from all 6 retailers over 3 years. Now national mass retailer only, 2025 only (same window as q15): 327 × $25 = $8,175. Other retailers' ASN fees are unknown and excluded. The "zero late deliveries" premise below no longer holds: on-time is 95.7% overall / 95.9% national mass retailer (1,948 late deliveries), below the 98% floor; the verdict states this but does not dollarize the OTIF fine.

**Correction (2026-09-24, later):** The 98% floor was Walmart's 2021 combined OTIF rule. Since 2024-02-01 the targets are 90% on-time for prepaid (measured at arrival by MABD), 98% ready for collect pickup, 95% in-full per merchandise category (SPS Commerce supplier wiki; Walmart's own spec is behind Retail Link). The data has no prepaid/collect field, so prepaid is assumed. q13 now scores Walmart the way Walmart does, replicating otif-blind-spot's scoring (matches canonical cy2025 exactly): on-time 97.6% vs 90% (meets), **in-full 86.2% vs 95% (misses by ~9 pts)** — in-full is the real gap, not on-time. The 95.7% on the page measures ship date vs requested date at the brand's dock, so it is labelled "shipped by requested date" and never set against Walmart's target. Do not quote 98% as Walmart's overall OTIF bar; do not compare a ship-date on-time rate with Walmart's arrival-based target.

**Correction (2026-09-28):** The 86.2% is the share of Walmart POs shipped complete (units received cover units ordered, per shipment), a real metric but not Walmart's in-full score. Walmart's in-full scorecard is case-weighted: cases delivered ÷ cases ordered, per PO line, monthly (registry anchor A5.16, cinderhaven-data-realism). q13 no longer compares 86.2% with the 95% target. Walmart fines 3% of COGS on late or short cases. Sources disagree on whether the fine is gated on the monthly score (SPS Commerce: all non-compliant cases; 8th & Walton: "cumulative by month"; RetailPath: missing the target does not mean a fine on every shipment), and only Walmart's own documents can settle it. Registry anchor A5.17 assumes no gate, as a modeling assumption; public copy is worded to be true either way. The fine is still not dollarized. On-time (97.6%) is still a share of shipments, not case-weighted.

**Correction (2026-09-28, later):** q13 now scores Walmart OTIF by case, as A5.16 defines it: 2025 on-time 95.6% (cases delivered by MABD ÷ cases ordered, excluding 127 lines shipped Dec 31–Jan 5 with no delivery date yet; 94.7% if they count as late) and in-full 97.9% (whole cases delivered ÷ cases ordered). Both pass in all 12 months, so Walmart's exposure in q13 is the ASN fee, not OTIF. The 86.2% share of POs shipped complete and the all-retailer "shipped by requested date" card are removed.

**Why:** In the Cinderhaven dataset, all 46,760 shipments have `is_on_time = true` (zero late deliveries). Late ASN is the only live OTIF signal — and it's the blind spot the question targets: Walmart counts late ASN as an OTIF violation even when product arrives on time.

---

## 2026-06-10 — Q14 uses 13-week vs prior 13-week window

**Decision:** Velocity decay measured as trailing 13 weeks vs weeks 14–26 (not 8 vs 8).

**Why:** The 8-week window captured Q4 2025 seasonal growth (+19–24%) for every SKU, masking any structural trend. The 13-week window provides a fuller quarter of comparison and is more aligned with how buyers review scan data.

---

## 2026-06-10 — Q15 DSO via 90-day delivery-to-payment window join

**Decision:** DSO = avg(received_date − delivery_date) joined by retailer_id with `delivery_date BETWEEN received_date − 90 AND received_date`.

**Why:** No direct order-to-payment key exists. The 90-day window matches each remittance to recent deliveries by the same retailer. This gives a ~44-day DSO consistent with standard Net-30/45 CPG terms.

---

## 2026-06-10 — Canonical deduction backlog is cross-channel; gate checks retailer-only

> Figures updated 2026-06-30: cross-channel backlog is **$1.35M** (16,917 rows), retailer-only ~$1.12M (14,947 rows). Original entry cited the pre-06-20-tuning $1.59M; the scope-separation decision below is unchanged.

**Decision:** The canonical "Deductions — total backlog $1.35M" covers all 9 trading partners (retailer + distributor). The Question Engine's q10 — and therefore `check_canonical.py` — validates only the retailer portion from `fct_retailer_deductions`. This is intentional scope separation, not drift.

**Why:** `fct_retailer_deductions` is a retailer-scoped mart by design. Distributor deductions live in a separate table. The gap between the cross-channel $1.35M and the retailer-only gate value is documented. Expanding q10 to include distributor data would require a separate question or a schema join not currently supported.

**Do not:** change the gate's expected value to the cross-channel $1.35M. The gate correctly validates the retailer-only scope. If a cross-channel deduction question is added, it gets its own check with its own expected value and explicit scope annotation.

---

## 2026-06-10 — Q01 is the reference implementation

**Decision:** Q01 (`engine/questions/q01_biggest_customer.py`) is the full pattern. All subsequent questions follow it exactly — YAML threshold loading, DB query, rule logic, VerdictResponse construction.

**Why:** Consistency makes the rules library readable and auditable. The repo being readable is part of the transparency pitch.

## 2026-11-30 — q12's materialize scripts are retired; this repo writes nothing to the warehouse

**Decision:** `scripts/materialize_q12.py`, `scripts/remat_q12_by_sku.py` and their guard-wiring test are deleted. The repo gets no writer login. The platform drops the empty `the_question_engine` schema (platform DECISIONS, 2026-11-30). The repo gets a reader login at the platform's U12.

**Why (owner):** The deployed q12 runs `_SQL_ALL_SKUS` live against the platform's marts and reads neither `q12_summary` nor `q12_by_sku` (HANDOFF). A hand-run script whose output the live app ignores does not justify a production credential.

## 2026-12-06: q09 keeps the platform mart's contribution, labelled; not definition R

**Decision (Claude, for owner review):** q09 still reads `mart_channel_contribution` (= canon `margin.contribution_commercial_pct`, 49.01%). The page now shows the total's share of gross revenue, says it is cumulative over every order, gives the full formula, and says how Channel Profitability Analysis's definition R differs.

**Why:** Definition R (owner ruling 2026-12-05) covers channel-profitability-analysis and the capital tool. Moving q09 to R would add an assumed labour cost computed in this repo and make q09 stop matching the canonical figure. Labelling changes no number.

**Do not:** compute a contribution margin in this repo; if q09 moves to R, the platform mart (or the canon) moves first.

## 2026-12-06: No claim about buyers, retailer behaviour or timing without a dated source on the page

**Decision:** Verdict copy states what the data and the engine's thresholds show. A claim about the outside world cites a source opened that day, with the date, in the rule note; a source URL that carries a real retailer name stays in a code comment. Removed on 2026-12-06: q07 GDSN delay and "will fail" claims and "next sync window"; q14's two buyer claims; q04 "Industry expectation". Sourced: q13 (three SPS Commerce articles).

**Not covered:** the q14 question title ("before the buyer notices?") and the pre-rendered `static/pdfs/`, which still carry the old copy until re-rendered. Both closed by the owner rulings below.

## 2026-12-06: Owner rulings on PR #4 (q13 late ASN, q14 title, README labels, stale PDFs, q09)

**Decision (owner):**
1. q13 keeps the $8,175 and its calculation. The page states the tool's definition (an ASN is late when sent after the ship date) and says a retailer's own rule may differ. No retailer is named.
2. q14's question is "Which SKUs are slowing down?".
3. The README names no real retailer or distributor; it uses the role labels (national mass retailer, club retailer, natural grocer, regional natural grocer, conventional grocer, Distributor A/B/C).
4. Stale one-pagers are withheld, not deleted: `config/pdfs.yaml` lists q07, q10, q12, q13, q14. `/api/pdf/<id>` returns 404 for them and the UI hides their links. After `make pdfs` re-renders one, delete its id from that list.
5. q09 stays as labelled (entry above).

## 2026-12-18 — The live app connects as its own read-only login

**Decision:** `ask-cinderhaven`'s `DATABASE_URL` secret uses `the_question_engine_reader`, not the `postgres` superuser. The login is a non-superuser member of `cinderhaven_reader`, read-only by default, and can write to no table or schema.

**Why:** Owner's instruction, 2026-12-18; the platform planned this reader login on 2026-11-30. Access comes through `cinderhaven_reader` because dbt strips grants it does not list when it rebuilds. That role also reads a few platform schemas this app does not use (`costing`, `copack`, `voidfinder`).

**Scope:** The live app only. The local `.env` is unchanged. The password exists only in the Fly secret.

**Do not:** point the live app back at the superuser.

## 2026-12-18 — The headline counts the questions the engine answers: thirteen

**Decision (owner):** the headline, meta description and Open Graph description say thirteen. q05 and q06 stay on the page as links to their full tools, below the thirteen under "Answered by their own tools", outside the count. No "coming soon" wording.

**Why:** the page promised fifteen and answered thirteen. The tools behind q05 and q06 have shipped; the data is the gap. The live database has no ingredient-to-product lot tracing (q06). It can answer q05 only from the distributor payments table, which is not the EDI tool's own data.

**Scope:** every count on the page and in this repo's current docs. The label's position and wording were a session call, for owner review. Supersedes the reason given on 2026-06-10 for the two stubs; fifteen stays the ceiling.

**Do not:** raise the count until a native verdict is live. Follow-ups are in PLAN.md.

## 2026-12-18 — q04 is labelled baseline

**Decision (owner):** q04 (trade spend) says "baseline scenario". No figure moves: $1,116,468 of deductions, 87% ($971,431) operational waste.

**Why:** It was labelled distressed but never filtered for it. `fct_retailer_deductions` has no scenario column, and the total is the baseline one.

**Scope:** `config/questions.yaml`, the q04 module (docstring, meta, method note), the `config/thresholds.yaml` comment, the test. Supersedes the q04 part of 2026-06-10; the rule that each question declares its scenario stands. q06 still says distressed: it is a stub.

**PDF:** the q04 one-pager is withheld until it is re-rendered, because it prints the old label.

## 2026-12-18: config/questions.yaml is the source for go-deeper links (Claude, for owner review)

**Decision:** Each module's `go_deeper_link` equals its entry in `config/questions.yaml`, and a test enforces it for all 15 questions.

**Why:** The two copies had drifted: all 13 live questions linked to pages that returned 404.

**Scope:** the 15 question modules and the 13 PDFs, which print the link. Changing a link means editing both files and re-rendering that PDF. The PDF note in the q04 entry above is closed: q04 was re-rendered and is served again (PR #27).

**Do not:** point a go-deeper link at a lailarallc.com path without loading it first.

## 2026-12-24 — Trade is never counted twice (Claude, for owner review)

**Decision:** q01 and q10 leave out billbacks the platform marks as inside the trade allowance; q10's win rate divides by the dollars disputed.

**Why:** In the rebuilt world a promo billback is one part of its payment's trade allowance (platform U11, ruling 20261223-2316), so adding the two counts trade twice. Today's production still has billbacks on top of the allowance, so today's figures must not move. The code reads the platform's own flag, `int_all_deductions.inside_trade_allowance`, through `to_jsonb`: missing or false, every row counts as before; true, the row is left out. No switch to remember on go-live day.

**Scope:** `q01`, `q10`. The win rate counts every dispute, over a trade claim too, as the canon does. **Open for the go-live:** q04 calls billbacks the planned share of deductions. Once they are inside the allowance that comparison needs new words; it adds nothing twice, so it is not changed here.
