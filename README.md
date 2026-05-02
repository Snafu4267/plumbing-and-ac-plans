# Owner-operator outreach research

This project supports finding and prioritizing **owner-operators** of small-to-mid trade service businesses (HVAC, plumbing, electrical, similar) who feel payroll and crew strain personally—not corporate or PE-backed operators.

## How you actually want to work (time-saving)

**Goal:** avoid spending hours clicking Maps one business at a time. The plan is a **scraper-style pipeline**: pull many **candidate** businesses from Maps (via an API), then **score** them (rubric—by hand at first, automation later in **`PLAN.md`**).

**What exists today:**

- **Phase 1 — Maps discovery:** [SerpAPI](https://serpapi.com/) via `python -m owner_operator_leads` (see below). Saves JSON under **`data/raw/discovery/`**.
- **Phase 2 — Website heuristics:** `python -m owner_operator_leads analyze -i …` fetches each company **website**, extracts visible text, and writes **guess** signals (`s1`…`s10` style) aligned to **`docs/lead-research/scoring-rubric.md`**. Saves under **`data/raw/website_analysis/`**. **Not perfect** — use your judgment; **`null`** means “couldn’t tell from the site.”
- **Phase 3 — Wayback snapshot summary:** `python -m owner_operator_leads historical -i …` queries the **Internet Archive** (nearest snapshot URL + capped CDX “digest” count and first/last archived timestamps per website URL). Saves under **`data/raw/historical/`**. Cache defaults to **`data/raw/wayback_cache/`**. **Default `--delay 2.5`** seconds — keep Archive load polite. No SerpAPI usage.
- **Phase 4 — Rubric scoring in code:** `python -m owner_operator_leads score -i …` turns Phase 2 heuristics into a **single 10-point tally** (`s1`…`s10` as **0/1**, plus **`score_total`**). **`null`** heuristic fields count as **0**; when **`s10`** was **`null`** and the Maps listing reports **`review_count` ≥ 20**, **`s10`** can be filled from the listing (**skip** that with **`--no-listing-s10`**). Saves under **`data/raw/scored/`**.
- **Phase 5 — Spreadsheet export:** `python -m owner_operator_leads export -i …` writes **`data/raw/exports/`** — **CSV** (UTF‑8 BOM) by default or **`--format xlsx`** (native Excel via **openpyxl**, installed with **`pip install -e .`**). Optional **`--summary PATH`** emits a **JSON digest** (counts plus **score** stats that match what you see under **`score_total`** in the sheet). Excel adds a **`Summary`** worksheet unless **`--no-summary-sheet`**.

### SerpAPI setup (paid key; hourly rate vs your time)

1. Install [Python](https://www.python.org/downloads/) **3.11+** if needed.
2. In this folder: `python -m pip install -e .` (**`.xlsx`** export relies on **`openpyxl`**, bundled as a dependency). Developers running tests should use `python -m pip install -e ".[dev]"` (adds **`pytest`** only).
3. Copy **`.env.example`** to **`.env`** in the **same folder as this README**, then put your key on the line `SERPAPI_API_KEY=your_key_here` (no spaces around `=`). **Never** commit `.env` (it is ignored by git). The discovery command reads this file automatically if the variable is not already set in Windows.
4. Optional: you can set the variable only for one session instead (PowerShell: `$Env:SERPAPI_API_KEY = "…"`).

### Run discovery (stay inside the free 250 searches/month)

The CLI is tuned to use **as few SerpAPI searches as possible**:

- **Default:** `--max-pages 1` → **one billable search per command** (about one Maps results page, up to ~20 rows). Each extra page costs **another** search.
- **Disk cache:** responses are stored under **`data/raw/serpapi_cache/`** (gitignored). **Re-running the same query** reads the cache and counts as **0 new SerpAPI searches** (printed on the summary line).
- **Auto-save:** each run writes **`data/raw/discovery/run_<timestamp>_<slug>.json`** with places + usage stats. Use **`--no-save`** only if you really want no file.
- **`--no-cache`** skips cache (forces a live API call—use sparingly on the free tier).
- **`--print-json`** echoes the places list to the screen; otherwise only a short **summary** goes to the screen and the full data is in the saved file.

```text
python -m owner_operator_leads -q "plumber Conroe TX" --town conroe
python -m owner_operator_leads discover -q "HVAC Magnolia TX" --town magnolia
```

### Phase 2 — Analyze websites from a Phase 1 file

Uses real HTTP `GET`s (subject to sites’ availability and polite `--delay`; default **1.5 seconds** between sites). Cached HTML defaults to **`data/raw/website_cache/`**.

```text
python -m owner_operator_leads analyze -i data/raw/discovery/run_20260201_plumber_conroe_tx.json
```

Pilot check (only **3** URLs): **`--max-sites 3`**. Flags: **`python -m owner_operator_leads analyze --help`**.

### Phase 3 — Wayback snapshot summary (Internet Archive)

Queries **Wayback Availability** plus a **CDX digest-collapsed** list (bounded by **`--cdx-cap`**) for each **`website`** in the Phase 2 JSON. **Does not spend SerpAPI quota.** Respect shared infrastructure: **`--delay`** defaults to **2.5 s** between sites.

```text
python -m owner_operator_leads historical -i data/raw/website_analysis/run_20260501_194912_phase2.json
```

Try only two rows: **`--max-sites 2`**. Output: **`data/raw/historical/run_<timestamp>_phase3.json`**. Cache dir: **`data/raw/wayback_cache/`**. Full flags: **`python -m owner_operator_leads historical --help`**.

### Phase 4 — Final rubric tally (CSV-ready)

Reads a Phase **2** JSON, keeps original `website_analysis` for audit, and adds **`places[].rubric_scoring`** (resolved signals + **`score_total`**).

```text
python -m owner_operator_leads score -i data/raw/website_analysis/run_20260501_194912_phase2.json
```

Default output: **`data/raw/scored/run_<timestamp>_phase4.json`**. Use **`export`** on that file (or rerun **`export`** on Phase 2 after scoring—export prefers **`rubric_scoring`** when present). Flags: **`python -m owner_operator_leads score --help`**.

### Phase 5 — Spreadsheet export (CSV or Excel)

Produces rows that match **`docs/lead-research/pilot-list-template.csv`**. By default the file also includes **`rating`**, **`address`**, **`fetch_status`**, **`fetched_word_count`**, and **Wayback** columns (**`closest_wayback_snapshot_iso`**, **`cdx_distinct_snapshots`**, etc.). Use **`--no-extra-columns`** for **pilot columns only**.

**CSV (default):** UTF‑8 with BOM — opens cleanly in Excel on Windows.

**Excel workbook:** **`--format xlsx`** writes a native **`.xlsx`**. Adds a **`Summary`** worksheet (counts, meta, **`score_total`** distributions). Omit it with **`--no-summary-sheet`**.

**JSON digest:** **`--summary path/to/report.json`** writes aggregate stats aligned with **`score_total`** in the spreadsheet (including Phase **2** partial sums when Phase **4** was not run), plus Phase **4**–only distributions for audit.

```text
python -m owner_operator_leads export -i data/raw/website_analysis/run_20260501_194912_phase2.json
python -m owner_operator_leads export -i data/raw/scored/run_20260501_phase4.json --format xlsx --summary data/raw/exports/run_20260501_digest.json
```

Defaults: **`data/raw/exports/<input_stem>_sheet.csv`** or **`_sheet.xlsx`** depending on **`--format`**. Use **`python -m owner_operator_leads export --help`** for all flags (`-o`, **`--summary`**, **`--no-summary-sheet`**, etc.).

Need more rows from the *same* search? Only then raise limits, e.g. **`--max-pages 2 --max-results 35`** (costs up to **2** searches unless cached).

**Towns:** `--town conroe | magnolia | montgomery` uses the pilot centers in **`src/owner_operator_leads/regions.py`**.

### Tests (developers / checks)

```text
python -m pytest tests/ -v
```

## Rubric, CSV template, methodology

- **`docs/lead-research/`** — **scoring-rubric.md**, **research-template.md** (still useful for **how to score** and what to open on each site), **pilot-list-template.csv**.
- **`docs/market-analyst-brief.md`** — Outreach language and “who fits” thinking.

## Plan / build phases

**`PLAN.md`** — **Phase 5** adds CSV (default), optional **Excel** output, **`Summary`** sheet / JSON digest; export still prefers **`rubric_scoring`** when present.

## License

Add a license file if you plan to share or open-source this work.
