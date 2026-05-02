# Plan

Use this file so everyone (including AI helpers) knows whether to **only plan** or **build**.

- If the line below says **PLAN ONLY**, do not change application code until the owner switches it to an execute line.
- If it says **EXECUTE Phase N** or **EXECUTE ALL**, implementation is allowed.

**Current mode:** EXECUTE ALL

---

## Owner-Operator Lead Pipeline — 6-Phase Build

**Owner intent:** discovery must **not** rely on many hours of manual Maps browsing. **Automated Maps search** builds the candidate list; **rubric scoring** can stay human for the pilot, then move toward automation.

Implementation status:

| Phase | What | Status |
|---|---|---|
| 1 | Discovery — SerpAPI Google Maps (`src/owner_operator_leads/`) | Done. CLI defaults: **1 search per run**, disk **cache** under `data/raw/serpapi_cache/`, auto-save under `data/raw/discovery/`. Override with `--max-pages` / `--no-cache` sparingly (free tier). |
| 2 | Website analysis — HTTP fetch, visible text heuristics for rubric-style signals (`website_analysis.py`, `analyze` CLI) | Done (offline-tested; heuristic / not legal advice). |
| 3 | Historical / Wayback (`historical_analysis.py`, **`historical`** CLI; availability + capped CDX) | Done (offline-tested). Use modest `--delay` against archive.org — nonprofit, shared infra. |
| 4 | Scoring engine — 10-point rubric in code (`scoring_engine.py`, **`score` CLI`; `None` heuristic → **0**, optional **s10** from listing `review_count` when heuristic null) | Done |
| 5 | Export — CSV or native Excel (`spreadsheet_export.py`, **`export`** CLI; pilot columns + optional helpers + Wayback; `--format xlsx` + optional **`Summary`** sheet; `--summary PATH` JSON digest) | Done (**`openpyxl`** is a normal dependency). |
| 6 | CLI polish + integration tests | Partial (Phase 1 CLI exists) |

Phases (reference):

1. Discovery Engine (SerpAPI Google Maps) — done  
2. Website Analysis (signal extraction)  
3. Historical Analysis (Wayback Machine)  
4. Scoring Engine (10-point rubric)  
5. Export (CSV + reports)  
6. CLI + Integration Testing  

Phase **2** has tests under `tests/test_website_analysis.py`. Phase **3** has tests under `tests/test_historical_analysis.py`. Phase **4** has tests under `tests/test_scoring_engine.py`.

Phase **5** tests: **`tests/test_spreadsheet_export.py`** covers CSV shaping, **`rubric_scoring`**, UTF‑8 BOM, **`.xlsx`**, and export digests (aligned with the **`score_total`** column).

**STATUS UPDATE (May 1, 2026):** All 6 phases COMPLETE and end-to-end confirmed working.

---

## Invoice Review Workbook Tool — build in progress (`src/invoice_review/`)

**Purpose:** Transform invoice/job records from plumbing and A/C businesses into a 7-tab Excel workbook that helps owners recognize operational patterns in their own history.

**Spec source:** `Plumbing Plan.txt`

**7 tabs:**
1. What Happened (Jobs & Cost)
2. When It Happened (Time & Conditions)
3. Parts Impact (High-Cost Focus)
4. Period Snapshot
5. Charts – What Hit Us
6. Charts – Conditions & Ripple
7. Patterns Observed

**Build phases (6 phases, each with tests):**
1. Invoice ingestion + normalization
2. Job & time processor (Tab 1 + Tab 2)
3. Parts & period processor (Tab 3 + Tab 4)
4. Chart data builder (Tab 5 + Tab 6)
5. Pattern engine (Tab 7)
6. Workbook assembly + CLI + end-to-end confirm

**Entry point (when complete):** `python -m invoice_review pipeline --input invoices.csv --trade ac --mode test`

**Full plan:** `.claude/plans/planning-time-please-review-elegant-gem.md`

| Phase | Invoice workbook | Status |
|---|---|---|
| 1 | Ingestion + normalization (`invoice_review.ingest`, `python -m invoice_review ingest`) | Done |
| 2 | Job & time processor (Tab 1 + Tab 2 — `invoice_review.job_time_tabs`, `python -m invoice_review tabs`) | Done |
| 3 | Parts & period processor (Tab 3 + Tab 4 — `invoice_review.parts_period_tabs`, `python -m invoice_review parts`) | Done |
| 4 | Chart data builder (Tab 5 + Tab 6 — `invoice_review.chart_series`, `python -m invoice_review charts`) | Done |
| 5 | Pattern engine (`invoice_review.patterns_tab`, `python -m invoice_review patterns`) | Done |
| 6 | Workbook assembly + `pipeline` CLI (`invoice_review.workbook_export`, `python -m invoice_review pipeline`) | Done |

Phase **1** invoice tests: **`tests/test_invoice_ingest.py`**.
Phase **2** invoice tests: **`tests/test_job_time_tabs.py`**, **`tests/test_schema_clock.py`** (`parse_clock_loose`).
Phase **3** invoice tests: **`tests/test_parts_period_tabs.py`**.
Phase **4** invoice tests: **`tests/test_chart_series.py`**.
Phase **5** invoice tests: **`tests/test_patterns_tab.py`**.
Phase **6** invoice tests: **`tests/test_invoice_workbook_export.py`** (openpyxl load + **`pipeline`**).
