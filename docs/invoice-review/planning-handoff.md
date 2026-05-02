# Claude / planning handoff — Invoice Review workbook

**Scope:** Invoice workbook track only—not Maps scraping / lead pipeline.

---

## If you’re tired (human) or the chat feels fuzzy (app)

Sleepiness and long sessions affect **everyone**—you lose thread; assistants lose nuance; tools feel harder than they are. That’s normal, not a personal failure.

**Low-energy protocol:**

1. **Don’t rely on memory.** Open **this file** (or paste its path into Claude) instead of reconstructing context from scratch.
2. **One question per message** when possible—planning stays clearer than a laundry list at 11pm.
3. **Copy the “TL;DR” block below** into a new chat if the old one got long or weird.
4. **Build days:** switch to Cursor only when you have a single concrete task; paste one short “do this” line at the top.

---

## TL;DR (paste into a fresh Claude chat)

- **Goal:** Turn invoice/job CSVs into a **7-tab Excel workbook** that helps an owner **see their own history**—small slice or full archive, same logic.
- **Done in code:** Ingest → tabs 1–4 → chart **datasets** for tabs 5–6 → pattern lines tab 7 → **`pipeline`** writes **`.xlsx`** with **all sheet data**.
- **Not done yet:** **Drawn charts inside Excel** on tabs 5–6 (tables are there; chart *graphics* are a follow-on).
- **North star:** Trends and **pain points that cost money** when dollar fields exist; otherwise hours/OT/parts as honest proxies.
- **Repo paths:** spec `Plumbing Plan.txt`, status `PLAN.md`, code `src/invoice_review/`, command `python -m invoice_review pipeline -i FILE.csv -o OUT.xlsx`.

---

## Spec and code map

| What | Where |
|------|--------|
| Written spec | `Plumbing Plan.txt` |
| Phase checklist | `PLAN.md` (invoice rows) |
| Python package | `src/invoice_review/` |

**CLI commands:** `ingest` · `tabs` · `parts` · `charts` · `patterns` · **`pipeline`**

---

## What actually ships today

- Flexible CSV headers + optional **source profiles** (`--source-profile`).
- **Tabs 1–4:** tables. **Tabs 5–6:** **data tables** ready for charts (not embedded chart objects yet). **Tab 7:** short **Observation** lines + tunable **`PatternThresholds`** (`--pattern-thresholds` JSON).
- **`pipeline`** fills all seven sheets with data.

---

## Review finding (don’t forget when planning)

Embedded **Excel chart shapes** (bar / stack / combo) are **not** in the file yet—only the numbers. Next build chunk if you want visuals without clicking Insert Chart yourself.

---

## Owner intent (aligned)

- **Scale:** smallest export → full history; same pipeline.
- **Tone:** recognition and trends—not lectures, not blame.
- **“Hurt”:** **money** when the export has dollars; else strain proxies, labeled when data is thin.
- **YoY:** same idea, needs **defined comparable periods**—not built as its own mode yet.

---

## Workflow

- **Planning / words:** Claude (or any chat)—bring **this doc** or the TL;DR.
- **Coding:** Cursor—one task, paste a contract line at the top.

---

## Optional next builds (Cursor)

1. Embedded charts on tabs 5–6 (keep it simple first).
2. Money columns + rollups when CSVs have dollars.
3. Year-over-year / period compare once rules are chosen.

---

*Invoice workbook track. Last updated for tired brains and short attention spans.*
