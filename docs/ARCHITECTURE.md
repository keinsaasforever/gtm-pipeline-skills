# GTM Pipeline — Architecture

## Two Workflows

### Company-First (Finite Markets)

Use when you have a company list or a known industry.

```
┌─────────────────────────────────────────────────────────────────────┐
│                     COMPANY-FIRST WORKFLOW                          │
└─────────────────────────────────────────────────────────────────────┘

 ┌──────────────────┐
 │  company-search  │  Providers: FullEnrich, directories, Parallel FindAll,
 │                  │  Firecrawl Agent, web scraping
 └────────┬─────────┘
          │ csv/input/companies_raw.csv
          ▼
 ┌──────────────────────┐
 │  company-enrichment  │  Phase 1: Enrich (Parallel, SimilarWeb,
 │                      │  Firecrawl, SerpAPI)
 │                      │  Phase 2: ICP scoring → icp_score 0–100
 └────────┬─────────────┘
          │ csv/intermediate/companies_scored.csv
          │
          │  [optional gate: icp_score >= 70 to save credits downstream]
          │
          ├──────────────────────────────────┐
          ▼                                  ▼
 ┌─────────────────┐              ┌──────────────────┐
 │  signal-search  │              │  people-search   │
 │                 │  (parallel   │                  │
 │  3 sources:     │   or         │  company mode:   │
 │  - Parallel web │   sequential)│  find contacts   │
 │  - Firecrawl    │              │  at companies    │
 │  - Parallel     │              │                  │
 │    enrichment   │              │  persona mode:   │
 │                 │              │  no company list │
 └────────┬────────┘              └────────┬─────────┘
          │ csv/intermediate/signals.csv   │ csv/intermediate/contacts_found.csv
          │ (used as message context)      │
          │                               ▼
          │                    ┌──────────────────┐
          │                    │  contact-filter  │  Rank by job tier, industry tier,
          │                    │                  │  location tier, company size,
          │                    │                  │  ICP keywords
          │                    └────────┬─────────┘
          │                             │ csv/intermediate/contacts_filtered.csv
          │                             ▼
          │                    ┌──────────────────────┐
          │                    │  people-enrichment   │  Email: Kitt → FE → Pipe0 → BC
          │                    │                      │  Phone: Pipe0 → FE → BC
          │                    └────────┬─────────────┘
          │                             │ csv/output/contacts_enriched.csv
          │                             ▼
          └──────────────────► ┌─────────────────┐
                               │   Sales Agent   │  CSV import: messages + outreach
                               │                 │
                               └─────────────────┘
```

---

### Signal-First (Infinite Markets)

Use when you have no company list — discover companies based on buying behavior.

```
┌─────────────────────────────────────────────────────────────────────┐
│                     SIGNAL-FIRST WORKFLOW                           │
└─────────────────────────────────────────────────────────────────────┘

 ┌─────────────────────────────┐
 │  signal-search (discovery)  │  FindAll by signal criteria, Firecrawl Agent,
 │                             │  LinkedIn Job Exporter, Exa Websets (via Pipe0)
 └─────────────────┬───────────┘
                   │ csv/input/companies_raw.csv  (raw company names from signals)
                   ▼
          ┌──────────────────────┐
          │  company-enrichment  │  Enrich + ICP score discovered companies
          └────────┬─────────────┘
                   │ csv/intermediate/companies_scored.csv
                   │
                   │  [optional gate: icp_score >= 70]
                   ▼
          ┌──────────────────┐
          │  people-search   │
          └────────┬─────────┘
                   │
                   ▼
          ┌──────────────────┐
          │  contact-filter  │
          └────────┬─────────┘
                   │
                   ▼
          ┌──────────────────────┐
          │  people-enrichment   │
          └────────┬─────────────┘
                   │
                   ▼
          ┌─────────────────┐
          │   Sales Agent   │
          └─────────────────┘
```

---

## CSV Handoffs

| Output File | Written By | Read By |
|-------------|-----------|---------|
| `csv/input/companies_raw.csv` | company-search | company-enrichment |
| `csv/intermediate/companies_enriched.csv` | company-enrichment Phase 1 | ICP scoring (Phase 2) |
| `csv/intermediate/companies_scored.csv` | company-enrichment Phase 2 | signal-search, people-search |
| `csv/intermediate/signals.csv` | signal-search | Sales Agent import (context) |
| `csv/intermediate/contacts_found.csv` | people-search | contact-filter |
| `csv/intermediate/contacts_filtered.csv` | contact-filter | people-enrichment |
| `csv/output/contacts_enriched.csv` | people-enrichment | Sales Agent import |

---

## Cost Checkpoints

The pipeline has natural checkpoints where credits are spent. Review output quality before continuing.

```
company-search          ← credits: Parallel FindAll or Pipe0 searches
        ↓
company-enrichment      ← credits: Parallel (~$0.025–0.05/row)
        ↓
[ICP gate icp_score ≥ 70]  ← saves downstream credits (signal-search, people-search)
        ↓
signal-search           ← credits: Parallel web search + enrichment, Firecrawl, OpenRouter
        ↓
people-search           ← credits: Pipe0, BC Lead Finder, FE Finder
        ↓
contact-filter          ← no API cost — local classification only
        ↓
people-enrichment       ← credits: Kitt + FullEnrich (email), Pipe0 + FullEnrich (phone)
```

---

## Provider Summary

| Skill | Recommended Provider | Alternative |
|-------|---------------------|-------------|
| Company search | Parallel FindAll | Firecrawl Agent |
| Company enrichment | Parallel enrichment | SimilarWeb, Firecrawl |
| ICP scoring | Any LLM via OpenRouter | Claude directly |
| Signal web search | Parallel (processor: pro) | SerpAPI |
| Website crawl | Firecrawl | — |
| People search | Pipe0 | BC Lead Finder, FE Finder |
| Email enrichment | Kitt, then FullEnrich | Pipe0, then BetterContact |
| Phone enrichment | Pipe0 | FullEnrich, then BetterContact |

---

## Shared Files

All skills read from `~/.claude/skills/gtm-pipeline/_shared/`:

| File | Purpose |
|------|---------|
| `conventions.md` | Field names (snake_case), terminology, provider disambiguation |
| `local.md` | Personal config — GTM_ENV_PATH (gitignored) |
| `local.example.md` | Template to copy when setting up |
