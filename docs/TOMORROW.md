# Tomorrow — start here

No preamble. This repo is **two tools**: lead discovery/scoring (`owner_operator_leads`) and **invoice → workbook** (`invoice_review`).

## Links that matter

| What | Where |
|------|--------|
| Repo on the web | https://github.com/Snafu4267/plumbing-and-ac-plans |
| Claude / planning continuity + tired-mode | `docs/invoice-review/planning-handoff.md` (same path on GitHub) |
| Predictive doc + Season 4 = Phase 4 | `docs/P-and-AC-Ideas.md` |
| Build checklist | `PLAN.md` |
| Spec language for the workbook | `Plumbing Plan.txt` |

## Commands you’ll actually run

```bash
cd "path-to-this-repo"
python -m pip install -e .

# Full workbook from a CSV
python -m invoice_review pipeline -i YOUR.csv -o OUT.xlsx

# Dry-run JSON only (no Excel)
python -m invoice_review charts -i YOUR.csv
python -m invoice_review patterns -i YOUR.csv
```

Tests: `python -m pytest tests/ -q`

## Ground truth

- **Pipeline works:** seven sheets, data in all tabs. **Charts on tabs 5–6 are tables only** until someone adds openpyxl chart objects.
- **Vendor CSV quirks:** register aliases in `source_profiles.py`, `--source-profile NAME`.
- **Pattern wording tunable:** `--pattern-thresholds FILE.json` (see `PatternThresholds` in `patterns_tab.py`).

## Split brain on purpose

- **Planning / story / “what are we building”:** Claude — paste **`planning-handoff.md`** or its TL;DR at chat start.
- **Changing code / tests:** Cursor — one task per thread, paste a one-line ask at the top.

## If tomorrow is a bad brain day

Open **`planning-handoff.md`** section *If you’re tired*. Don’t rebuild context from memory.

---

*File purpose: avoid re-explaining the repo on low sleep. Edit this file if the workflow shifts.*
