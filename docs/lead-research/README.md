# Lead Research — Owner-Operator Discovery

This folder contains the research methodology, rubric, and data for identifying small-to-mid plumbing and HVAC companies run by owner-operators who personally feel payroll and crew strain.

---

## Files in This Folder

| File | Purpose |
|---|---|
| **scoring-rubric.md** | 10-point evaluation checklist. Score 7+ = priority outreach. |
| **research-template.md** | Step-by-step guide for manually finding and evaluating companies by region. Reusable across all regions. |
| **pilot-list-template.csv** | Blank CSV template for recording company research data. Copy and rename per region. |
| **pilot-list-montgomery-county-tx.csv** | Active research data for Montgomery County, TX (Montgomery, Magnolia, Conroe). |
| **research-notes.md** | Observations, patterns, rubric adjustments, and readiness to scale (written after pilot is complete). |

---

## Quick Start

### Phase 1: Montgomery County, TX Pilot

**Time-saving discovery (preferred):** Build the **candidate list** with the repo’s SerpAPI Maps script (see root **`README.md`**) — several queries per town, save JSON, then **seed** your CSV instead of hand-clicking dozens of Maps pins.

**Rubric and sites (still human for now):** Use `research-template.md` for **what to open** (Maps listing → site → score) and `scoring-rubric.md` for **0/1 signals**. Copy **`pilot-list-template.csv`** → **`pilot-list-montgomery-county-tx.csv`**.

1. **Read** `scoring-rubric.md` to understand the 10 signals  
2. **Read** `research-template.md` for evaluation order (minus “find on Maps by hand” when you used the script)  
3. **Copy** `pilot-list-template.csv` → `pilot-list-montgomery-county-tx.csv`  
4. **Fill** 25–50 rows: names from discovery output, then score from web/GBP  
5. **Validate** the rubric: do 7+ scores look like owner-operators? Do 0–3 look corporate/franchise?  
6. **Write** `research-notes.md` with observations and readiness to scale  

Later pipeline work (see root **`PLAN.md`**) automates more of steps 4–5.

---

## Expanding to New Regions

When ready to research a new region (e.g., Harris County, Fort Bend County, Brazoria County):

### Step 1: Define the Region
Copy `pilot-list-template.csv` to a new regional file (same column headers). Add rows with **`region`** and **`town`** filled—other columns can stay blank until each company is researched—or add one row per company as you go. Columns match **`pilot-list-template.csv`** (`s1_*` … `s10_*` rubric signals are `0` or `1`; **`score_total`** should equal their sum unless you intentionally override and note why).

### Step 2: Copy the Template
```bash
cp pilot-list-template.csv pilot-list-harris-county-tx.csv
```

Then update the region header rows.

### Step 3: Use the Same Research Template
Open `research-template.md` and:
1. Update the "Region Definition" section (new county, new towns)
2. Update "Search Keywords" with new town names
3. Follow the exact same "Research Workflow" steps
4. Follow the same "Completion Criteria" and "Quality Checklist"

**No process changes needed.** The template is region-agnostic.

### Step 4: Combine Results Later
Once you have data from multiple regions, create a master CSV:

```bash
# Combine all regional CSVs into one
cat pilot-list-montgomery-county-tx.csv pilot-list-harris-county-tx.csv > pilot-list-all-regions.csv
```

Then filter/sort by score, region, or other fields.

---

## Scaling Decision Points

| Milestone | Decision |
|---|---|
| After 25 companies in Montgomery County | Is the rubric separating owner-ops from franchises clearly? If yes, proceed to full region. |
| After 50 companies in Montgomery County | Is score distribution skewed (too many 8–10, or too many 0–3)? Reweight signals if needed. |
| After Montgomery County is complete | Expand to Harris County? Fort Bend County? Brazoria County? (All in Southeast Texas cluster) |
| After 3 counties (150–200 companies) | Same stack: script + rubric; consider data vendor (Outscraper, Apollo) if SerpAPI limits or cost dictate. |

---

## Data vendor alternatives (optional)

If SerpAPI volume or pricing is a poor fit, bulk Maps-style exports are possible via **Outscraper**, **Apollo**, or a **custom scraper** (Playwright, etc.). Tradeoffs: cost, maintenance, and Terms of Service for each source. The in-repo **SerpAPI** path is the default **coded** discovery unless you switch the stack in **`PLAN.md`**.

---

## Important Constraints

- **All data fields are optional.** If a company doesn't have a website, record "not found" and move on.
- **Partial visibility is better than exclusion.** Record what you can see.
- **Never include secrets.** Do not record passwords, API keys, or owner personal data (SSN, address, etc.)
- **Score conservatively.** If uncertain on a signal, score 0.

---

## Success Criteria for Pilot Phase

Before marking the pilot complete:

- [ ] 25–50 companies researched in Montgomery County
- [ ] Each company has a rubric score (0–10) and one-line notes
- [ ] Spot check: 5 companies scoring 7+ look like owner-operators
- [ ] Spot check: 5 companies scoring 0–3 look like corporate/franchise
- [ ] Rubric produces clear separation (not a flat distribution)
- [ ] CSV is clean, sortable, and has no duplicates
- [ ] `research-notes.md` documents observations and any rubric adjustments

---

## File Naming Convention

When you expand to new regions, name CSVs consistently:

```
pilot-list-{county-name}-{state}.csv

Examples:
- pilot-list-montgomery-county-tx.csv
- pilot-list-harris-county-tx.csv
- pilot-list-fort-bend-county-tx.csv
- pilot-list-all-regions.csv (combined)
```

This makes it easy to filter, sort, and merge data later.

---

## Questions?

Refer back to:
- `scoring-rubric.md` for how to score a company
- `research-template.md` for how to find and research a company
- This README for how to expand to new regions

---

## Next Steps

1. Copy `pilot-list-template.csv` and name it `pilot-list-montgomery-county-tx.csv`
2. Start researching Montgomery, Magnolia, and Conroe using `research-template.md`
3. Score each company using `scoring-rubric.md`
4. After 25–50 companies, validate the rubric
5. Write `research-notes.md`
6. Decide on next region or automation path
