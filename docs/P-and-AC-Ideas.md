# P and A/C Ideas — Predictive Targeting System

**Status:** PLAN ONLY (awaiting execution signal)  
**Date Created:** 2026-05-02  
**Version:** 1.0

---

## Vision

Transform reactive emergency service business into proactive, predictive revenue capture.

**From:** "We respond to customer calls when systems fail."  
**To:** "We identify at-risk properties before failure, offer preventive contracts, capture stable revenue."

---

## Core Problem

Service businesses (plumbing, HVAC) spend money reacting to:
- Emergency calls (high stress, premium labor rates but reactive)
- Seasonal spikes (unpredictable customer load)
- Equipment failure cascades (one compressor fails → customer buys it → we don't)

**The Hard Point:** Money going out without visibility into what's driving it.

**The Opportunity:** Use 1 year of invoice history + property data + weather to identify which homes will need service in the next 12 months, then target them proactively with maintenance contracts.

---

## Success Metric

**Baseline:** "We don't know which homes will call us next."

**Success:** "We identify 100+ homes at high failure risk in our service area, reach out with preventive maintenance offers, and convert 30% to maintenance contracts or pre-emptive repair packages."

**Financial Impact:** Capture planned revenue instead of emergency revenue (better margins, predictable workload, better staffing).

---

## Data Requirements

### Input: 1 Year of Invoice History

For each service call, capture:
- **Invoice date**
- **Service address** (street, city, ZIP)
- **Job type** (AC repair, water heater replacement, emergency call, etc.)
- **Parts cost** (what you paid for parts)
- **Labor cost / hours** (what it cost in labor)
- **System fixed** (compressor, water heater, main line, etc.)

### Enrichment: Property + Weather Data

For each address:
- **Property age** (year built: 2005? 2015?)
- **System ages** (HVAC install year, water heater age, plumbing material/age)
- **Property value** (correlates to customer ability to pay)
- **Loan type** (VA, FHA, conventional, cash)
- **Owner type** (primary residence, rental, investment property)

For each invoice date:
- **Actual weather** (high/low temp, precipitation)
- **Normal weather** (30-year average for that date)
- **Deviation** (was it 15°F hotter than normal?)
- **"Weather hype"** (was it forecasted as extreme? media attention?)

---

## Architecture

### Phase 1: Invoice Ingestion & Property Matching
- Read 1 year of invoice CSV/JSON
- Parse address field
- Match to property database (Zillow, county assessor, public property records)
- Extract: year built, system ages, property value, loan type, owner type
- **Output:** Enriched invoice dataset with property context

### Phase 2: Weather Overlay
- For each invoice date, fetch actual weather (Open-Meteo API)
- Calculate deviation from 30-year normal
- Identify "hype events" (forecasted extreme, media coverage)
- Tag each invoice with weather context
- **Output:** Invoice data with weather deviation and hype flags

### Phase 3: Risk Scoring
- For each property, calculate failure risk score
- Inputs:
  - System age (water heater 12+ years = high risk)
  - Last service date (older last service = higher risk)
  - Failure history (repeat issues = higher risk)
  - Weather stress (extreme weather on aging systems = higher risk)
  - Property type (older homes = higher risk)
- **Output:** Risk tier (High / Medium / Low) for each property

### Phase 4: Opportunity Mapping
- Identify all properties at High risk
- Filter by:
  - Service area (geographic radius from your base)
  - Loan type (prioritize VA loans if targeting veteran demographic)
  - Property value (higher value = better able to pay)
  - Owner type (primary residence = more stable than rental)
- **Output:** Ranked list of properties to target with maintenance/repair offers

### Phase 5: Financial Projection
- Calculate revenue opportunity:
  - "X homes at high risk"
  - "Historical conversion rate: Y%"
  - "Average maintenance contract value: $Z"
  - "Projected 12-month revenue: $total"
- Break down by:
  - AC/compressor risk (seasonal, summer)
  - Plumbing/water heater risk (age-based, winter spikes)
  - Main line risk (age-based, winter freeze)
- **Output:** Business case for proactive maintenance campaign

### Phase 6: Targeting & Campaign Export
- Generate list of properties to contact
- Export formats:
  - CSV for mail merge (maintenance contract offer letter)
  - Map view (where are the high-risk properties clustered?)
  - Customer segment view (by loan type, property value, risk tier)
- Include:
  - Property address
  - Owner name (if available from public records)
  - Risk tier and reason (e.g., "HVAC 18 years old + last service 3 years ago")
  - Recommended offer (compressor inspection, water heater health check, etc.)
- **Output:** Campaign-ready contact list

---

## Data Sources

| Data | Source | Notes |
|---|---|---|
| Property year built | Zillow API, county assessor, redfin | Free / paid options available |
| System ages | Property tax records, building permits, Zillow | May require paid data or manual lookup |
| Loan type (VA) | VA loan database (public), property records | VA loans are often public record |
| Weather actual | Open-Meteo API (free, no key) | Historical archive available |
| Weather normal | NOAA 30-year normals | Free, by ZIP code |
| Property value | Zillow Zestimate, Redfin, county assessor | Free estimates available |

---

## Implementation Notes

### Challenge: Property Data Matching
- Invoices may have incomplete/inconsistent addresses
- Match logic: (street + city + ZIP) or (street + ZIP) to handle variations
- Manual review for ambiguous matches

### Challenge: System Age Data
- Not always available in public records
- Fallback: Infer from property age (assume original system) + adjust if service history shows replacement
- Plumbing is hardest: copper vs. PVC vs. polybutylene — infer from property age range

### Challenge: VA Loan Identification
- Not all states publish VA loan data
- Workaround: Use demographic targeting (veteran community data available)
- Or: Cross-reference with VA Benefits database (if available in your area)

### Challenge: Privacy
- Public records are public, but must comply with local privacy laws
- Do not store or share personal data unnecessarily
- Use for internal targeting only (letter to property owner OK, data brokering is not)

---

## Success Criteria

✅ **Phase 1:** Ingest 1 year of invoices, match 90%+ to property records  
✅ **Phase 2:** Overlay weather, identify deviation patterns  
✅ **Phase 3:** Score all properties, identify High-risk tier  
✅ **Phase 4:** Generate ranked target list (top 100-200 properties)  
✅ **Phase 5:** Calculate ROI: "If we convert 30% at $500/year, we gain $X in revenue"  
✅ **Phase 6:** Export campaign-ready mailing list  

---

## Execution Readiness

- [ ] Invoice data available (1 year, cleaned)
- [ ] Property database API identified (Zillow, assessor, etc.)
- [ ] Weather API ready (Open-Meteo is free)
- [ ] Loan type data source identified
- [ ] System architecture approved
- [ ] Ready to hand to Cursor for Phase 1

---

## Next Steps

1. **Confirm invoice data quality:** Are addresses complete? Are costs captured?
2. **Identify property data source:** Zillow API? County assessor? Budget?
3. **Confirm target geography:** Service area boundaries?
4. **Confirm loan type filter:** Focus on VA loans, or broader?
5. **Approve risk scoring logic:** System age thresholds, weather weights, etc.

---

*Plan prepared by Claude | Ready for Cursor execution*
