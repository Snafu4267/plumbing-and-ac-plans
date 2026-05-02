# Last phase build — reminder (stopping point)

**When:** Work session closed with invoice workbook + repo publication integrated.  
**Scope:** What got built and shipped at the end of the **invoice** track (phases 1–6 in `PLAN.md`), plus docs/repo hygiene—not the predictive `P-and-AC-Ideas` execution (still plan-only for enrichment).

---

## Shipped in code

| Area | What |
|------|------|
| Ingest | Flexible headers, `SourceHeaderProfile` + `register_source_profile` / `--source-profile`, `IngestBatch.source_profile` |
| Tabs 1–4 | `job_time_tabs`, `parts_period_tabs` per `Plumbing Plan.txt` |
| Tab 5–6 data | `chart_series` — bar counts, stacked hours, combo, ripple calendar |
| Tab 7 | `patterns_tab` — `PatternThresholds`, JSON via `load_pattern_thresholds_json`, `--pattern-thresholds` |
| Phase 6 | `workbook_export` — 7 sheets, `write_invoice_review_workbook` / `build_invoice_workbook` |
| CLI | `ingest`, `tabs`, `parts`, `charts`, `patterns`, **`pipeline`** (`-i`, `-o`, trade/mode, combo-bar, source-profile, pattern-thresholds) |
| Tests | `tests/test_*.py` per phase; full suite was green at last run (`pytest tests/ -q`) |

## Explicitly not in the last build

- **Embedded Excel chart objects** on tabs 5–6 (openpyxl **tables** only; owner can Insert Chart from selection, or a future pass adds `BarChart` / etc.).
- **YoY / period-compare** as its own feature—same pipeline can slice CSVs; comparison logic not added.
- **Dollar columns** as first-class ingest fields beyond what CSV already maps—still alias-driven.

## Repo / docs published

- **GitHub:** `https://github.com/Snafu4267/plumbing-and-ac-plans` (branch `master`).
- **`docs/invoice-review/planning-handoff.md`** — Claude continuity + tired-mode protocol.
- **`docs/TOMORROW.md`** — blunt next-session start (commands + links).
- **`docs/P-and-AC-Ideas.md`** — Season map (Season 4 = Phase 4), foundation block in Phase 1, links to repo + handoff.

## One-line “where to look”

- **Run book:** `docs/TOMORROW.md`  
- **Product spec:** `Plumbing Plan.txt` + `PLAN.md`  
- **Handoff for planning chats:** `docs/invoice-review/planning-handoff.md`

## Optional next build (when you resume)

1. openpyxl charts on tabs 5–6 (separate chart objects; combo as bar+line side-by-side if library won’t merge).  
2. Money-aware fields + rollups when exports have dollars.  
3. Period-compare or YoY once period rules are fixed.

---

*Purpose: stop without losing context. Update this file when the next build chunk lands.*
