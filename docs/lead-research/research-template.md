# Research Template — Lead Company Discovery

## Purpose

This template is a step-by-step guide for manually researching plumbing and HVAC companies in a target region. It's designed to be repeatable across multiple regions and scalable as the research expands.

---

## Region Definition

Before starting, define your target region clearly:

| Field | Example |
|---|---|
| **Region Name** | Montgomery County, TX |
| **Target Towns/Cities** | Montgomery, Magnolia, Conroe |
| **Search Radius (miles)** | 30 miles from town center |
| **Primary Industry** | Plumbing & HVAC/AC |
| **Research Period** | 2026-05-01 |

---

## Research Sources (in order of preference)

### Source 1: Google Maps (Primary)
- **Why:** Most complete business listings, owner info, reviews, contact details
- **How:** Open Google Maps → Search "[plumbing company Montgomery County, TX]" or "[HVAC repair Conroe TX]"
- **Advantages:** Owner names visible, Google reviews indicate real customer base, phone/website accessible
- **Time estimate:** ~2–3 minutes per company

### Source 2: Google Business Profile (Secondary)
- **Why:** Owner verification, hours, photos, direct contact
- **How:** Search company name on Google → click "Business" tab
- **Advantages:** Confirms owner name, shows review count, direct link to website
- **Time estimate:** ~1 minute per company (if already found on Maps)

### Source 3: Business Website (Tertiary)
- **Why:** Tone, crew size, service descriptions, owner language
- **How:** Click website link from Google Maps or GBP
- **Advantages:** Full context on marketing tone, service types, emergency availability
- **Time estimate:** ~2–3 minutes per company (read homepage and about page only)

### Source 4: LinkedIn Company Page (Optional, for verification only)
- **Why:** Confirm headcount and org structure
- **How:** Search company name on LinkedIn
- **Advantages:** Employee count, headcount trends, org chart visibility
- **Time estimate:** ~1 minute per company (check "about" tab only)

**Note:** Do NOT visit sources beyond these without explicit approval. Social media profiles, reviews sites other than Google, etc. are out of scope.

---

## Search Keywords by Town

Use these keywords to find relevant companies. Adapt for each town name.

### Plumbing Companies
- "[Town] plumbing"
- "[Town] plumber"
- "[Town] plumbing repair"
- "[Town] emergency plumbing"
- "plumbing services near [Town]"

### HVAC/A/C Companies
- "[Town] HVAC"
- "[Town] air conditioning"
- "[Town] AC repair"
- "[Town] heating and cooling"
- "[Town] emergency HVAC"

### Mixed Plumbing + HVAC
- "[Town] plumbing and HVAC"
- "[Town] home services"

---

## Research Workflow (per company)

### Step 1: Find on Google Maps
1. Use search keywords above
2. Click on a business result
3. Record basic info (name, phone, address)
4. Open company website link (if available)

### Step 2: Verify on Google Business Profile
1. Check owner name (if shown)
2. Count reviews (need 20+ for 1 point)
3. Check hours (emergency 24/7 = 1 point)
4. Note any franchise disclaimers

### Step 3: Review Website
1. **Homepage:** Look for owner name, personal tone, crew size language
2. **About Page:** Check company history, owner story, family references
3. **Services:** Confirm residential + emergency services
4. **Contact:** Verify direct phone vs. call center (local area code = 1 point)
5. **Red flags:** Note any ServiceTitan, enterprise software, or multi-location language

### Step 4: Score Using Rubric
Use `docs/lead-research/scoring-rubric.md` to assign 0–10 points.

### Step 5: Record in CSV
Use **`pilot-list-template.csv`** (copy per region—see [`README.md`](README.md)). One row per company: identity fields, **`review_count`** (number or blank), **`s1_*`–`s10_*`** each `0` or `1` per **`scoring-rubric.md`**, **`score_total`** (0–10, normally the sum of the ten signals), one-line **`notes`**, **`date_researched`** (`YYYY-MM-DD`). Save after each entry.

---

## Completion Criteria per Company

You have enough information to score when you can answer:

- [ ] Business name and owner name (if visible)?
- [ ] Phone number (local or 1-800)?
- [ ] Website URL (or "none found")?
- [ ] Google Maps URL (link to the listing)?
- [ ] Crew size signal (1–10 or >10)?
- [ ] Service types (residential, emergency, after-hours)?
- [ ] Review count (20+, <20, or 0)?
- [ ] Marketing tone (personal/family or corporate)?
- [ ] Any franchise or enterprise software signals?

If you can answer 6+ of these with confidence, you can score. If not, move on and mark as "Insufficient data."

---

## Notes on Ambiguous Cases

### When you find a company but can't access the website
- **Record phone and Google Maps URL**
- **Score based on visible signals only**
- **Note:** "Website unavailable" — still valid for scoring

### When a company has minimal Google presence
- **Record what's visible (phone, address, maybe a review)**
- **Score 0 on reviews (if <20)**
- **Note:** "Minimal online presence"
- **Do not exclude—partial data is better than exclusion**

### When a company appears to be a franchise
- **Record it anyway**
- **Score 0 on the "no franchise" signal**
- **Note:** "Appears to be [franchise name] franchise"
- **Include in CSV for later reference**

---

## Time Budget

| Task | Time per Company | Notes |
|---|---|---|
| Find on Maps | 2–3 min | Search, click, basic info |
| Website review | 2–3 min | Homepage + about page only |
| Score | 1 min | Use rubric checklist |
| Record in CSV | 1 min | Copy/paste into row |
| **Total per company** | **6–8 min** | Roughly 8–10 per hour |

**Target:** 25–50 companies = 3–7 hours of research

---

## Quality Checklist

Before marking the pilot study complete:

- [ ] At least 25 companies researched (target: 30–50)
- [ ] Each company has a score (0–10)
- [ ] High-scoring (7+) companies look like owner-operators (spot check 5 records)
- [ ] Low-scoring (0–3) companies look like corporate/franchise (spot check 5 records)
- [ ] No obvious duplicate records in CSV
- [ ] All notes are one-liners (not essays)
- [ ] CSV is clean and sortable by score

---

## Expansion to Other Regions

Once Montgomery County pilot is complete, reuse this template for new regions:

1. **Update "Region Definition"** section with new county/towns
2. **Update "Search Keywords"** with new town names
3. **Copy the pilot-list CSV** and rename for new region (e.g., `pilot-list-harris-county.csv`)
4. **Repeat research workflow** (same steps, new region)
5. **Combine all regional CSVs** later in a master list with a "Region" column

**Scalability note:** This template requires no code changes to support unlimited regions. Just update the region name and town names, then repeat.

---

## Common Mistakes to Avoid

1. **Overthinking scores:** Use the rubric. If uncertain, score conservatively (lower).
2. **Skipping companies without websites:** Record them anyway with "Website not found."
3. **Writing long notes:** Keep notes to one line. Save detailed thoughts for research-notes.md.
4. **Not recording the Google Maps URL:** Always include it—makes follow-up easier.
5. **Skipping franchises:** Record them. They help calibrate the rubric.
6. **Stopping at 5 companies:** Push to at least 25 to see patterns.

---

## When to Stop Researching

Stop when:
- You have 25–50 companies, OR
- You've searched all major towns in the region and exhausted visible results, OR
- You notice patterns repeating (e.g., all new results are franchises)

Do NOT aim for 100+ companies in the pilot phase. Quality calibration matters more than volume.
