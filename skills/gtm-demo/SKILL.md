---
name: gtm-pipeline:demo
description: Generate a demo lead list of enriched contacts (10 per segment, 2 segments, 30 max) with personalized message examples. Use when a demo is requested interactively, someone asks to "create a demo for [client]", or a webhook prompt describes a target audience (for an unattended webhook run use gtm-demo-headless instead). Enforces demo mode restrictions (email only, no phone, 70-credit cap). Chains people-search → contact-filter → people-enrichment → (optional signal-search) → message generation. Pass `--with-signals` (or ask the user) to enable a buying-intent scoring pass before message generation — pricier but produces sharper, signal-anchored messages.
---

# Demo

Generate a demo lead list of enriched contacts with personalized message examples: **10 per segment,
2 segments, 30 hard maximum, 70 credits hard**.

This is the **interactive** variant: it may ask the user a clarifying question when a must-have is
genuinely ambiguous, and the operator can override any default. For an **unattended webhook run use
`gtm-demo-headless`**, which is the same pipeline with every decision pre-made and zero questions.

**Read `~/.claude/skills/gtm-pipeline/_shared/conventions.md` before executing.**

**Reference scripts — use them, don't rewrite them:** `references/` holds the scripts every demo run
used to hand-write (BetterContact search, FullEnrich fallback, draft checker, output builder, deck
renderer, deck QA), and `references/README.md` holds the data contract they share (`messages.json`,
`context/deck.json`). Run them from `{client-slug}-gtm/`.

---

## When to Use

- Webhook trigger: user submits a free demo form describing their target audience
- Goal: prove the AI agent writes authentic, non-generic outreach using real leads
- Scope: 10 contacts per segment, enriched with LinkedIn + email, one message pair each

## Demo Restrictions

- **No phone numbers at all** — email only. Never enrich them, and never copy a published one (imprint, website, job
  ad) onto a card, into the CSV or into a headline number: a list of public switchboard numbers makes it look as if
  the engine finds nothing better. When the request asks for phones, name them as a shortfall.
- **Size: 10 contacts per segment, 2 segments by default** (split evenly), 3 when the prompt names
  three customer groups (Step 1b), otherwise a third segment only if the first two came back short
  and coverage is there. **30 contacts is the hard maximum**, and
  **one contact per company** — a second contact at the same company only to fill a gap at the end.
  A bigger number the requester asks for does not raise the cap; it raises what you say in the
  hand-off ("this is your first lead list, and we can extend it").
- Message generation is optional but recommended
- **Signal search is opt-in** — off by default. Enable via `--with-signals` flag or explicit user request. See Step 5.5.
- **Budget: 70 credits + USD 3 of web research per run, hard.** This covers everything: finder rows,
  email enrichment, signal/web calls. Track the spend in `run_log.md` as you go (each provider
  returns its own credit count — read it, don't estimate). **On reaching the cap the run stops
  buying, ships what it already has, and logs the shortfall.** It never asks for more, and it never
  buys "a few more rows to rank from".
- **Cost gate:** before the first paid provider call, state the expected spend (finders bill per person returned — BetterContact 0.10, FullEnrich 0.25 — so ~15 people is 1.50 to 3.75 cr; email: Kitt at USD 0.005 per address found and its checks at ~USD 0.0015 each are rounding errors, the fallback provider is the cost — budget ~10-15 email enrichment credits for the contacts Kitt misses; signals <USD 0.50 if enabled; a screening pass multiplies the search by 1 ÷ pass rate, since discarded contacts are billed too). Interactive: confirm with the user first. Headless: log the estimate in `run_log.md` and proceed, never block.
- **Pull enough, not best.** Buy `target ÷ expected pass rate` rows (≈1.5× with resolved filters),
  then stop. Ranking a large pool down to a small list means paying for every discarded row: a
  construction-software run (2026-09-17) bought 311 rows to deliver 30. If the first pull is off-segment, fix the *filters*
  and re-pull small; never widen the pull to compensate.

---

## Step 1 — Parse the Prompt & Establish the ICP

The webhook prompt describes the user's target audience. Extract:

**Must have:**
- What do you sell / offer?
- Who is your ideal customer? (industry, role, company size, location)
- What's your value proposition?
- What tone? (formal vs. casual, examples if possible)
- Is this for recruiting OR selling to customers?

**If not in the prompt, infer (do not stall):**
- Target job titles, location, company size/type

**Auto-resolve the requester before interpreting the audience** (fixes the recurring "what do
they even sell / why do they want this audience" gap):
1. **Resolve the requester's own domain** from their email (e.g. `name@acme.de` → `acme.de`),
   scrape/enrich it, and establish what *they* sell. Multi-offering companies: confirm **which
   product line** the demo is for — the prompt's stated product can mismatch the real one.
   **Read the sitemap before picking pages** (free, no crawl): `/sitemap.xml`, or the `Sitemap:` line
   in `/robots.txt` (an index file lists further sitemaps). From its URLs, pick the pages that show what
   the client sells and to whom (products and solutions, industries, customers, references and case
   studies, members, partners and dealers, about) and fetch those. The home page and its menu miss pages
   nobody links from the navigation. No sitemap → follow the home page's links.
2. **Determine the relationship to the target audience** — a target term (e.g. "call centers")
   is usually a segment they *sell to*, not what they are. Classify: sell-to / buy-from /
   acquire / partner / recruit. Persona keywords derive from this, not from a guess.
3. **List who they already work with, and keep them out of the demo.** A demo that pitches the
   client's own customers back to them is worse than a short one. Sources, all free: customer and
   reference pages, case studies, logos and quotes, and a partner/dealer/installer finder (often a
   public JSON feed behind the map). Save the list to `csv/input/client_existing.csv` and exclude by
   **domain**, never by name: a name match flagged three unrelated firms whose names merely began like
   three customers' ("Firma Schmidt u. Sohn" for "Firma Schmidt HS", a construction-supplier run,
   2026-09-18). A parent or sister company of a customer counts as the customer. On a FullEnrich
   people search, pass the list as `current_company_domains` with `exclude: true` (people-search →
   Provider A), so those companies drop before they are billed.
4. **Companies the prompt names as examples of its customers** ("Kunden wie Firma A, Firma B") are
   treated as existing customers: exclude them and their group, show lookalikes, and record the
   assumption. They are the best description of the segment, not leads.

**Interactive vs deployed (headless):**
- **Interactive:** if a must-have is genuinely ambiguous after auto-resolution, ask one concise
  clarifying question. Otherwise proceed.
- **Deployed / headless** (invoked via `claude -p` from the webhook — see Deployment): **never
  block on questions.** Infer every field from the prompt + requester-domain research, record
  assumptions in `context/icp.md` under an "Assumptions" heading, and proceed end-to-end.

Do NOT proceed to search until the ICP is clear enough to build a meaningful filter.

**Save ICP to:** `{client-slug}-gtm/context/icp.md` (include the offering, the relationship
classification, and any headless assumptions).

---

## Step 1b — Derive the Personas (before any paid call)

**A prompt almost never names job titles.** "We sell LCA software to the construction industry in
Norway and Sweden" says nothing about who signs. Deriving that is this step's job, not the search's:
without it the search falls back to broad title guesses and buys a market-wide pool.

Work it out from the client's own site (the pages scraped in Step 1 — customer/solution pages,
case studies and quotes are the best source; a customer quote names the buyer's exact title) plus
the offering:

1. **Segments** — **when the prompt names its customer groups, those are the segments**, 10
   contacts each, up to 3 within the 30 cap (a construction-supplier prompt named SHK firms, general
   contractors and FM firms: three segments). Only when the prompt names none: which buyer types the
   client sells to, in *their* words (a construction-software site: contractor, architect, developer,
   consultant), ranked by how
   prominently the site sells to each, **top 2** (Demo Restrictions). Record why the others were dropped.
2. **Tier 1 titles per segment** — the role that owns the problem day to day and would answer the
   message. Reference-check it: on a construction-software run the client's own quotes came from an
   "Environmental manager" at a contractor and a "Sustainability Manager" at a developer, which *is*
   the tier-1 list.
3. **Tier 2 titles** — the adjacent roles that own it when tier 1 does not exist (tender/estimating,
   design/BIM, technical, project development), plus leadership at small companies.
4. **Write them in the market's language, in the forms a title index actually stores.** Nordic and
   German titles are compounds: `miljøleder`, `bærekraftssjef`, `hållbarhetschef`, `KMA-chef`,
   `Nachhaltigkeitsmanager`. A token (`miljø`) does not match a compound in most indexes, so list
   the full compound forms, and add the English equivalents international staff use.
5. **Exclude tokens** — the look-alikes that waste rows: `student`, `praktikant`, `lærling`,
   `assistent`, `trainee`, plus offering-specific ones (for building carbon: comms-only
   sustainability roles, `ytre miljø` / soil-contamination roles, `social hållbarhet`).

Write all of it to `context/icp.md` under `## Personas` (segments, tier 1, tier 2, excludes, and one
line of evidence per tier-1 list). **No paid call before this block exists** — it is what makes the
Step 3 filters narrow, and it is the difference between a run over a named-brand list (one query per
company, 16 candidates for 12 leads) and a market-wide pull.

---

## Step 2 — Create Working Directory

Create the `{client-slug}-gtm/` directory structure as defined in `conventions.md`. Write the ICP definition to `context/icp.md`.

---

## Step 3 — People Search (10 per segment)

Use the **people-search** skill. Target = 10 per segment × the segments picked in Step 1b.

**Provider selection:** the general cadence is `conventions.md` → People-Source Cadence —
**FullEnrich Finder → BetterContact → Pipe0 → Amplemarket/Crustdata (last resort)**, max 2 attempts
per source, FE-first for SME / owner-led / non-English segments. **A demo inverts the first two:
BetterContact leads here** (0.10/lead against FE's 0.25/person, and `limit_per_company: 1` is what
spreads one fixed pull across distinct accounts, which a one-contact-per-company demo needs), with
FullEnrich second for what BC's index misses and for the filters only it has. Outside a demo, or
once several contacts per company are wanted, the general cadence applies unchanged. Both FE and BC
return LinkedIn URLs directly (needed for email enrichment). If no company list and a persona search
cannot bound the market, use the research route (3c) rather than **Parallel FindAll** / **BC
Search**. For directory/scrape-sourced company lists, search by company **name** + location, never
by exact domain (conventions #11).

### 3a — Resolve the filters against each finder's own value list (free, do it first)

The personas from Step 1b are filter *inputs*; every finder validates them against its own
vocabulary, and **an off-list value silently matches nothing** — a 0-lead result then reads as "this
market is empty" when it means "that word is not in the list".

| What | BetterContact | FullEnrich | Pipe0 |
|---|---|---|---|
| Industry | 120 Landbase values, **case-sensitive**, `company_industry` | LinkedIn industries, `_shared/fe_industries.txt` (490, case-insensitive) | catalog `industries.json` (435/501) |
| Region | country / "City, Country" | country / region string | `regions.json`, resolved or dropped |
| Headcount | `company_headcount_min/_max` integers | `current_company_headcounts` {min,max} | bracket enums |
| Titles | `lead_job_title` (contains), `lead_seniority`, `lead_department` | `current_position_titles`, `seniority` | per-search keys |
| Per-company cap | **`limit_per_company`** | none (persona pulls cluster) | none |

Grep the lists, never type a value from memory (`grep -i "construction" _shared/fe_industries.txt`;
BetterContact's 120 values, its revenue ranges and its known traps are in `_shared/finder_values.md`).
Write the resolved values into `context/icp.md` next to the personas.

**Map with judgement, then probe.** A segment's words rarely exist verbatim in a list. For each segment,
pick every value that describes it from **each** finder's list, using what you know about the industry:
synonyms, parent and child categories, the adjacent values its companies are actually filed under
(a machinery run, 2026-09-24: "Maschinenbau" has no BetterContact value, but FullEnrich has `Machinery
Manufacturing`, `Industrial Machinery Manufacturing` and `Automation Machinery Manufacturing`). Probe
each value **alone** at `limit 1` (a BetterContact probe that returns 0 is free) and keep only values
that return on-segment rows; a value that returns 0 alone is broken, not selective. Only when no finder
has a fitting value does the segment go to the research route: "Elektrowerkzeuge" exists in no list.

**If no industry value fits the request, or the resolved filters come back slim or off-segment
(<½ the target, or most rows in the wrong segment), stop filtering and switch to broad research**
(3c). Two probe queries decide this — don't spend a third.

### 3b — Default route: filtered people search

**BetterContact first** (0.10/lead, cheapest per row, and `limit_per_company: 1` is what spreads a
fixed pull across distinct accounts, which a one-contact-per-company demo needs), **FullEnrich
second** for what BC's index misses (SME / owner-led / non-English segments) and for filters only it
has (tenure, recent job change). Max 2 attempts each, then fall through. Both return LinkedIn URLs,
which Step 5 needs.

Pull `target ÷ expected pass rate` (≈1.5×), per segment, and stop at the target. Re-verify titles
and segment locally — every provider filter is advisory.

### 3c — Broad research route (when 3a says the filters don't fit, or the segment is list-shaped)

This is the route two earlier demos took, and it is cheap because the company list is free. **Take it directly,
without 3a probes, when the prompt names a list-shaped population**: an institution type (hospitals,
clinics, universities, schools, municipalities, public utilities), the members of an association, the
exhibitors of a fair, a ranking or a register. A finder's industry value is broader
than such a segment ("private clinic" only exists as `Hospitals and Health Care`), so a filtered pull
buys the wrong rows. For any other segment, 3a's two probes decide.
1. Enumerate a **finite company pool** from public sources: an industry ranking, a trade-association
   member list, a public register, a directory, a Wikipedia list, or a client-supplied CSV. Method:
   **company-search → *From a directory or open database*** (TinyFish search + fetch, free). Pick the
   list that carries the segment's distinguishing attribute (operator type, size, member status) and,
   ideally, each entry's website. Record the list URLs in `context/icp.md` → `## Search routing`. Cap
   the pool at ~2× the target companies. Verify each domain.
2. Then one people search over the pool (`limit` 5–8 per company, tier-1 titles), and pick one
   contact per company. BetterContact takes the whole pool in one call: `company: {include: [domains]}`
   + `lead_location` + titles + `limit_per_company: 3` (a machinery run: 44 domains → 115 people at 36
   companies, billed 0.0). A group brand needs its own domain (`brand-tools.com`, not the group's
   `group.com`). Precedent: 18 named brands → 16 candidates → 12 delivered; 21 clinics from a public
   hospital list → 47 candidates → 18 delivered.

**Route before searching** (`conventions.md` → Search Routing). Write the requirement split to
`context/icp.md`. A demo wants one contact per company, so **people first is the cheaper route
whenever the universe is bounded by filters** — the companies come out of the people search for
free. When the filters cannot bound it, 3c bounds it instead.

- **Pick the finder by the filters the ICP needs** (funding, hiring, revenue, B2B/B2C →
  BetterContact; tenure or a recent job change → FullEnrich). A filter beats research.
- **Any requirement that needs judgement** (a signal, a website trait, revenue from filings) is
  screened **after** the people search, on the companies it returned: pull `target ÷ expected pass
  rate` contacts, screen, drop the ones whose company fails. **Screen before Step 5** so email
  credits are only spent on survivors.
- **Company search first only** when the demo is meant to show the account list itself, or the
  prompt already comes with a company list. (3c is a different trigger: there the filters cannot
  express the segment at all, so the pool is enumerated from free public sources.)
- **Signal search first only** when a signal is mandatory *and* is the only way in (no filter
  covers it). Then: signal discovery → companies → people at those companies. A signal used to
  *rank* or to *hook* companies we already picked runs after the search, in Step 5.5.

**Key fields to collect:**
```
full_name, first_name, last_name,
job_title, company_name, company_domain,
linkedin_profile_url, location
```

Follow the people-search execution protocol: sandbox → test → review → run.

---

## Step 4 — Contact Filter (ICP Ranking)

Run **contact-filter** on the contacts found. Even small batches benefit from ICP ranking — it ensures the enrichment step focuses on the best-fit contacts, and it is where the Step 1b exclude tokens are enforced (provider title filters are advisory).

- Applies job tier, industry tier, location tier, and company size classification
- Rejects hard non-ICP contacts
- Ranks passed contacts by priority
- Output: `csv/intermediate/contacts_filtered.csv`

For demos: use a relaxed hard-reject threshold (allow tiers 1–5 to pass), prioritize ranking over filtering.

**Then take each company's name from its own homepage:** `python3 ~/.claude/skills/gtm-pipeline/_shared/company_name.py
csv/intermediate/contacts_filtered.csv`. A finder's name field is not the company's name (BetterContact returns
"Fundwisecom" for fundwise.com and "Harbor labs"), and every later step, the signal search above all, searches by it.
Fix the rows it lists under "check by hand".

---

## Step 5 — People Enrichment (Email Only)

Run **people-enrichment** on the filtered contacts. **Demo mode: email only, no phone.**

**Kitt is first, and a demo ships verified addresses or none** — never a second provider's guess:

1. **Kitt** — every contact (`_shared/kitt.py`, needs `KITT_API_KEY`). Full name + company domain,
   USD 0.005 per address found, misses free. Its own finds come back verified.
2. **One other provider, for Kitt's misses only** — FullEnrich v2 (`references/fe_enrich.py`), second in the
   people-enrichment email chain. **Stop there.**
   Walking an address through Pipe0 and BC is a pipeline thing; a demo does not buy the third or fourth try.
3. **The Kitt gate** — every address from step 2 goes back through `kitt.py`, which keeps `valid`
   and `valid-risky`. Risky is Kitt's catch-all verdict: the server accepts every address, so the
   mailbox can't be confirmed, and most DACH corporates run one (Paul, 2026-09-24: ship them).
   `unknown`, `invalid`, and an address Kitt never answered for lose the address: the verdict lands
   in `email_status` and `sanitize.py`'s `standard` policy passes `VALID` and `VALID_RISKY` only.
   Kitt's own finds are not re-checked. **A `valid-risky` find is a pattern guess** (the server
   accepts anything), so check it against the company's documented format (search
   "`<domain>` email format"): when Kitt's guess contradicts a format that covers ≥ 90 % of the
   company's addresses, use that format for the person and re-check it with `kitt.py --no-find`.
   A machinery run, 2026-09-24: Kitt gave `lastf@` and then `firstlast@` for the same person at a
   large electronics maker, where 98 % of addresses are `first.last@`.
   **One exception, `unknown` only** (2026-10-13): public-sector mail servers often don't answer
   Kitt's check. When the organisation's **own** website or own document (staff page, org chart,
   imprint, its own PDF) prints that exact address next to that person's name, put it back by hand
   after the last `kitt.py` pass (a re-run gates it again) with `email_status` `published`, and write
   that page's URL into `email_source`. Example: a city's IT head whose address is printed on the
   city's staff page. Never for `invalid`, never for a pattern or format guess, never from a
   third-party source (a directory, a data provider, an article on another site). The deck shows it
   with its own badge and never as verified (Step 7b).
4. **One address, one person.** Kitt can hand the same address to two people (one mailbox for two
   "Scott"s at one company, 2026-10-09), so `kitt.py` dedupes across contacts on every pass: a shared
   address stays only with the person its local part names (`scott.clay@` → Scott Clay); otherwise
   every contact loses it (`email_status` `shared`) and takes the rejected-address way below. A
   source that pairs the name and the address (the company's team page, imprint, a press release)
   ties it too: put it back by hand for that person and note the URL in `run_log.md`.

```bash
source "$HOME/.claude/skills/gtm-pipeline/_shared/resolve_env.sh" && \
while IFS= read -r line; do export "$line"; done < <(grep -E '^KITT_API_KEY=' "$GTM_ENV_PATH") && \
python3 ~/.claude/skills/gtm-pipeline/_shared/kitt.py \
  --input csv/intermediate/contacts_filtered.csv --output csv/intermediate/contacts_kitt.csv
# … then FE (references/fe_enrich.py) on the rows kitt.py left without an email, then the gate: …
python3 ~/.claude/skills/gtm-pipeline/_shared/kitt.py --no-find \
  --input csv/intermediate/contacts_fe_email.csv --output csv/intermediate/contacts_enriched.csv
```

**A rejected address never removes the contact.** Two ways out, in order:
1. **A spare at the same company** — another contact the search already found, whose address came
   back `valid` or `valid-risky`, takes the slot. The address is free: that pool is already paid for. Do **not** search for a
   replacement and do **not** walk to the next provider (Paul, 2026-09-23). **The spare passes the
   current-role check first**, the one the deck's method note claims for every card: still at that
   company in an on-persona role, read from a fresh source (FullEnrich `employment.current`, 0.25 cr,
   or the company's own team page, free), never from the finder row, which lags. A spare that fails
   it, or can't be checked, is no spare.
2. **No spare** — the contact keeps its card with the LinkedIn draft only and the `est-warn`
   "on request" badge (Step 7b). The company stays in the deck; only the address goes. A contact without a LinkedIn
   profile can't: with no kept address there is nothing to send, so it leaves the list.

Every kept email must also pass the **domain-identity cross-check** (the engine drops wrong-company
hits automatically).
**A company can mail from another domain than its website.** When its own evidence ties a second
domain to it (the imprint's or contact page's address, or a domain that redirects to the website),
write that domain into the optional `email_domain` column before the second provider runs
(space-separated when there are several); `references/fe_enrich.py` then
keeps an address on it. A similar name is not evidence. A supplier run, 2026-10-12: the site sat on
one domain, the imprint gave info@ on another that redirected to the site, and the check dropped
the right person's address on it. Read an imprint only through `_shared/legal_pages.py`
(conventions.md rule 15): never a data-protection or security officer, never a fax number.

Additional enrichment for message personalization (if available):
- LinkedIn headline and summary (when the finder returned them)
- Recent LinkedIn posts (2–3 per contact) — significantly improves message quality

**Minimum viable fields for message generation:**
```
name, job_title, company_name, linkedin_profile_url,
headline (optional), summary (optional), recent_posts (optional)
```

**Low yield:** if fewer than ~8 contacts survive filtering + enrichment, run one additional finder pass (next source in the People-Source Cadence) before proceeding to messages.

---

## Step 5.5 — Signal Search (Optional)

**If signals gate this run** (per Step 3 routing), run this step **before Step 5**, on the companies
the people search returned, and enrich only the contacts whose company keeps a signal. As a message
hook (the default when it's on), it stays here, after enrichment.

**Default: OFF.** Enable when:
- The user explicitly asks for signal-anchored messages
- The webhook prompt mentions buying triggers (funding, hiring, transformation, recent news)
- The client's offering depends on timing signals to make sense (e.g. "we help post-Series-A companies scale ops")
- A `--with-signals` flag is passed to the demo invocation

**Cost note:** adds ~USD 0.01–0.05 per unique company (web search + scoring). On a 10-contact demo, that's typically 5–10 unique companies, so <USD 0.50.

### Required inputs for signal-search

Signal-search needs three context files:
- `context/icp.md` — already collected in Step 1
- `context/offering.md` — the value-prop block from Step 1 (write it now if not already saved)
- `context/signal_criteria.md` — bulleted list of signal types relevant to the offering

If `signal_criteria.md` doesn't exist, ask the user: *"What would a company be doing right now that suggests they need what you offer?"* — capture 5–10 bullets and save.

### Run

```bash
# Build company list from unique companies in the enriched contacts
python3 -c "
import csv, sys
seen = set()
with open('csv/output/contacts_enriched.csv') as f, open('csv/input/companies_raw.csv', 'w', newline='') as out:
    reader = csv.DictReader(f)
    writer = csv.DictWriter(out, fieldnames=['company_name', 'company_domain', 'company_website'])
    writer.writeheader()
    for row in reader:
        c = row.get('company_name') or row.get('company') or ''
        if c and c not in seen:
            seen.add(c)
            writer.writerow({
                'company_name': c,
                'company_domain': row.get('company_domain') or '',
                'company_website': row.get('company_website') or row.get('website') or '',
            })
"

# Run signal-search on the unique companies
source "$HOME/.claude/skills/gtm-pipeline/_shared/resolve_env.sh" && \
while IFS= read -r line; do export "$line"; done < <(grep -E '^(PARALLEL_API_KEY|OPENROUTER_API_KEY|TINYFISH_API_KEY|FIRECRAWL_API_KEY|TAVILY_API_KEY|GEMINI_API_KEY)=' "$GTM_ENV_PATH") && \
  python3 ~/.claude/skills/gtm-signal-search/signal_search.py \
    --client-dir {client-slug}-gtm
```

The `resolve_env.sh` source line ensures `$GTM_ENV_PATH` is set even in a fresh shell (see signal-search SKILL.md / conventions). For the demo, leave Parallel enrichment **OFF**. After scoring, run the **site-search fallback** (signal-search Step 5c, `--crawl-only --site-search tinyfish`, free) on the companies left without a kept signal: at most 5 pages each, scored with the same rubric. `firecrawl` (≤ 7 credits per company) and `tavily` (1 credit) are selectable for comparison. Every company it turns up a signal for moves from ICP-first to Signal-first. When the signal criteria include hiring, signal-search also reads the companies' job feeds on its own (their ATS board, plus the Arbeitsagentur for German companies; free, no flag; signal-search "Hiring signals").

**LinkedIn topic posts are optional, off by default, and interactive only** (headless: never). Use them when the
client's best signal is people posting about a topic *and* the operator asks for it.
- **Search:** Pipe0 `posts:crustdata@1` searches LinkedIn posts by keyword, with no login. Set `keywords` (at most 6),
  `posted_within: past-month`, and `author_company_profile_urls` to the final companies' LinkedIn pages (take each
  page from the company's own homepage). Use `limit: 3` per company, at most 10 companies.
- **Cost:** 2 credits per post, and empty runs are free. Call it with curl, because Cloudflare rejects Python's HTTP
  client.
- **Learning (2026-10-06):** 10 D2C brands gave 4 posts and none from the brand's own team. The company filter also
  returns people who don't work there, so check `actor_headline`. One post, by the client's founder, showed that a
  target was already a customer.
- Not used in demos for now: the provider does not say how it collects posts, so the legal risk is high.

### Merge signals back into contacts

```python
import csv, json
signals = {}
with open('csv/intermediate/signals.csv') as f:
    for row in csv.DictReader(f):
        signals[row['company_name']] = {
            'overall_score': row.get('overallScore', ''),
            'scored_signals': row.get('scoredSignals', ''),
            'overall_summary': row.get('overallSummary', ''),
        }

rows_out = []
with open('csv/output/contacts_enriched.csv') as f:
    for row in csv.DictReader(f):
        s = signals.get(row.get('company_name') or row.get('company') or '', {})
        row['company_overall_score'] = s.get('overall_score', '')
        row['company_scored_signals'] = s.get('scored_signals', '')
        row['company_overall_summary'] = s.get('overall_summary', '')
        rows_out.append(row)

with open('csv/output/contacts_enriched.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
    w.writeheader()
    w.writerows(rows_out)
```

The message-generation step in Step 6 will then have `company_overall_summary` and `company_scored_signals` per contact — use the highest-scored **kept** signal as the message hook (Step 6 → Hook sources).

---

## Step 6 — Generate Message Examples

Generate **2–4 sample messages** before committing to the full batch.

### Message Structure

Every message must follow: **Hook → Bridge → Offer → Soft CTA**

| Part | Purpose | Length |
|------|---------|--------|
| Hook | What something specific to this person means for them (a kept signal's consequence, their own post), never the signal itself | 1 sentence |
| Bridge | Connect their situation to your offer | 1 sentence |
| Offer | What you provide, clearly stated | 1 sentence |
| CTA | A yes/no question that offers something free for a one-word reply. Never a call | 1 sentence |

**Total: 320–450 characters, blank lines included.** Layout: the greeting line, the hook on the next line, a blank line,
bridge + offer, a blank line, the CTA, a blank line, the sign-off (LinkedIn: greeting + hook, a blank line, offer + CTA).
Write each `p` field with single line breaks only (`email_p3` = "CTA\nsign-off"); `build_output.py` puts the blank lines
between `email_p1..3`, before the sign-off and between `li_p1`/`li_p2`, because the dashboard imports the joined draft
as it stands and its composer writes the same gaps.

### Quality Rules

**Base rules first.** When `_shared/local.md` sets `GTM_BASE_RULES` (the path to the operator's base message rules,
a JSON file of rule texts), read that file before writing the message prompt and carry every rule into
`prompts/message_prompt.md`. Its rules win over this section where the two differ, and no client wish switches
them off. Without it, the rules below apply as written. One home for the rules means a rule change reaches the
demos without editing this skill.

**The hook says what the signal means for them, never the signal itself.** The prospect knows their own news, job
ads and new role. A draft that states them back ("X hat im September die neue Marke vorgestellt", "X sucht gerade
einen Eventmanager", "since October you lead sales") reads machine-written, and the deck prints the signal right
next to the draft, so the repeat is the first thing the reader sees. Open on the consequence: what this kind of
event usually changes for someone in their role, now ("Wenn eine neue Marke in den nächsten Monaten ausgerollt
wird, …", "Gerade wenn ein Eventteam wächst, …"). Wrapping the signal into such a clause is fine; the dated fact
as the subject of the sentence is not. News, hiring, appointments and launches are never named. The one
exception: the person's own post may be named in a few words, never announced as seen or read.
`check_messages.py` flags a hook that copies its signal's words or names a job ad.

**Must have:**
- Specific hook (what their own post, career move or scored buying signal means for them — not generic, never the fact restated)
- Clear value proposition
- Natural, conversational tone
- Soft CTA

**Must avoid:**
- Repeating profile info they already know ("You work as X at Y")
- Generic observations ("impressive background", "I noticed you're in [industry]")
- Corporate jargon or buzzwords
- Pushy CTAs ("Let's schedule a call this week")

**The CTA is a free offer, asked as a question.** A first message never asks for a call, a meeting or "einen
kurzen Austausch". It ends with a yes/no question that offers something for a one-word reply, for example:
- "Soll ich dir mal Beispiele schicken?"
- "Soll ich dir skizzieren, wie das bei euch aussehen würde?"
- "Soll ich dir die Case Study von <Kunde> schicken?"

Variants A and B offer two **different** free offers; that is the A/B test. Both are questions. A statement such as
"Ich schicke dir gern zwei Beispiele." or "nehmt uns gern mit auf die Liste" asks for nothing and gets no reply.

**The LinkedIn message must make sense on its own.** It is shorter than the email, but the reader still has to see
why you write to them, what you offer in plain words and what you ask. Three product facts plus "Kurz anschauen?"
reads as "what does he want?". Add a sentence where the why or the what is missing. Don't pad a message that already
does all three.

**If Step 5.5 ran:** for each contact, build the hook on the highest-scored signal from `company_scored_signals` (what it means for them, never the signal restated) rather than on generic LinkedIn-post references. A score >= 70 signal anchored in real recent news is the strongest hook the demo can produce.

**Which signals hook a message.** Only strong ones: an acquisition, funding, a new site or
development centre, a capacity expansion, a new programme. A **product launch counts only when it
creates the very need the offering serves** (a machinery run: a power-tool maker's new battery
platform for a battery-validation AI; a new aircraft seat entering certification for requirements automation), never
because a recent news hook is wanted (a routine new tool generation stays ICP-fit). Record the
reason next to the score.

**Hook sources — exactly two.** (1) A **kept signal**: dated inside the window, citing its article.
(2) A **timeless fit fact**: what the company does, where, for whom and at what size, from its own
site, plus the person's role. A dated event (a project, contract, acquisition, report, sale, post)
that is not a kept signal never goes into a hook, a "why they fit" text or any other field, however
it reached you. Cost of skipping it (a construction-supplier run, 2026-09-18): the scorers wrote stale news into
free-text fit fields, the signal gate never saw it, and drafts at five companies plus one fit text
used events that had failed the gate (May to early July, and a post with no live link), which a
deck-side fix then had to strip out.

### Generation Process

1. Write a client-specific system prompt (save to `prompts/message_prompt.md`)
2. Generate 2–4 samples — include contacts with and without LinkedIn posts
3. Review against quality checklist above
4. If issues found, refine the system prompt and regenerate
5. **Only batch generate once quality is approved**
6. Write the drafts to `csv/intermediate/messages.json` (contract: `references/README.md`) and run
   `references/check_messages.py` until it prints CLEAN

### System Prompt Template (key sections)

```
- Client context: what they sell, who they target, their value prop, tone
- Forbidden rules: no profile repetition, no generic flattery
- Message structure: hook → bridge → offer → CTA
- Hook examples: with posts / without posts
- Character limit: 320–450
```

---

## Step 7 — Sanitize & Output

**Step 7a — Sanitize (mandatory, deterministic, no LLM).** `csv/intermediate/` keeps every field.
Before building anything lead-facing, run the shared sanitizer so the recurring hand-scrubbing
(provider labels, empty columns, bad emails, stale signals) happens automatically:

```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/.claude/skills/gtm-pipeline/_shared"))
from sanitize import sanitize_rows
clean, report = sanitize_rows(rows, email_policy="standard", max_signal_age_days=60,
                              require_email=False)   # keep the contact, drop only the address
# report → emails_blanked, emails_wrong_person, emails_name_mismatch,
#          rows_dropped_bad_email, signals_dropped, columns_dropped, messages_trimmed
```

**`require_email=False` is what makes a demo card survive a failed check** — the address goes,
the contact stays, and Step 7b gives it the `est-warn` badge and the LinkedIn draft only.

It drops bad-status emails (default keeps Deliverable/High-prob/Catch-all/Kitt `valid` + `valid-risky` + `published`), strips provider/source
labels + internal status codes, removes all-empty columns, drops stale/sourceless signals, and
enforces message length + em-dash rules. See `conventions.md` → Output Sanitization. Write the
result to `csv/output/`.

**Step 7b — Deliverables** (build from the sanitized `csv/output/` only):
1. **CSV** at `csv/output/contacts_enriched.csv`: lead data + generated messages (post-sanitize).
2. **Card deck** (HTML): the parameterized keinsaas-style deck — one card per contact with
   signal (source + date), decision-maker, and ready message. **Render it with
   `references/build_output.py` then `references/render_deck.py <out.html>`**, which fill the canonical
   `deck_template.html` from `context/deck.json`; do not hand-copy a prior client's deck or restyle
   from scratch. Drive it from the sanitized CSV +
   `context/` files. Assemble with the **sonnet** model. Deck anatomy (all baked into the template):
   - **Header + hero + 4 stat tiles** (3 when no card has a signal), then segment blocks. Group contacts into **Signal-first**
     (fresh, sourced buying signal ≤ 60d → `sig-hot` red signal box with a live `.sigsrc` source
     link + date, above the card's `sig-fit` "why they fit" box: the signal says why now, the fit
     says why them) and **ICP-first** (strong fit, no live signal → `sig-fit` blue "why they fit"
     box, no source link, built only from timeless fit facts: Step 6 → Hook sources). Use
     `.approach` blocks to frame each group; `.seg-meta` for counts.
   - Each card = collapsible `<details class="lead">`: favicon, company + domain, attribute tags
     (`tag-sig`/`tag-icp` as a coloured dot with its word, then location and language as plain tags), the signal/fit
     box, the decision-maker with LinkedIn + email and a deliverability badge (a dot with its word: green `est-ok`,
     grey `est-pub`, amber `est-warn`), and the message draft (email subject + body, then LinkedIn) with its A/B
     variant as plain muted text (`cta-chip`). **The badge states a fact, not a hope:** `est-ok`
     ("verified" / "verifiziert") where `email_status` is Kitt's `valid`, `est-ok` ("likely valid" /
     "wahrscheinlich gültig") where it is `valid-risky`; `est-pub` ("published on their website" / "auf der
     Website veröffentlicht") where it is `published`, never a verified claim. With any `published` address
     the third stat tile counts "email addresses" / "E-Mail-Adressen" instead of checked ones, and the
     method note must not say every address was checked. `est-warn` ("on request" / "auf Anfrage")
     for every card with no address — Kitt found none, or the one it checked came back unknown,
     invalid or unchecked (Step 5). On an `est-warn` card
     **drop the email draft and keep only the LinkedIn draft**. A contact without a LinkedIn profile is the reverse:
     the email draft only, and a link to the page that names them (`references/README.md`, data contract). A shared
     mailbox (info@, kontakt@) says "office mailbox" / "Büropostfach" before its verdict.
   - **List bar** carries a **Download-CSV button** (`.dl`) beside the Expand-all toggle; the
     footer carries a **CTA button** (`.cta-btn`, `{{MAIN_URL}}`) linking to **keinsaas's** booking
     page (the deck is a keinsaas pitch to the prospect, never the prospect's own booking link):
     https://calendar.google.com/calendar/appointments/schedules/AcZssZ3GtDafshGBFMT8j6ThW0mQ3wjSpKod2bJpu0KqktYZ7Mr-tcPQdHZ6bmN7EyIxqQ2Ln-AwLtZX
     (Paul 2026-11-20: the booking page for first Sales Agent calls). Its label is fixed in
     `render_deck.py`: "Strategie-Call buchen" / "Book a strategy call", never "Demo" (2026-12-21: the call has the
     demo, the list does not). Beside it, outlined, the
     **trial start** (`.cta-alt`, `{{ALT_URL}}`): "Jetzt 7 Tage testen" / "Try it for 7 days" →
     https://sales.keinsaas.com/signup?ref=demo, so a prospect who likes the list can start without a
     call (Paul 2026-11-18/20). `render_deck.py` fills both. These elements are the grafted-in pieces;
     the rest is the standard combined-deck look.
   - **The look follows the Sales Agent's own UI** (Paul 2026-12-18: premium, calm). Dark hero and footer, light
     list. Buttons on dark are a solid white pill (main) and an outlined pill (second), never a gradient, glow or
     shadow. Status reads as a coloured dot with its word (the Signal / ICP-Fit tags, the address badge), never a
     filled chip. No "gratis", "kostenlos" or "free" in the deck's own copy, no highlighted badges.
   - **The requester's own workspace (optional).** When someone built the requester a Sales Agent
     workspace and wrote its personal link to `deck/link.txt` (one line,
     `https://sales.keinsaas.com/open/<token>`, which asks for a code), that link is the main button:
     "Liste im Sales Agent öffnen" / "Open the list in Sales Agent". The booking becomes the outlined
     second button, and no sign-up button competes with them (Paul 2026-12-12). The hero note
     carries the same link as its button, "Im Sales Agent öffnen" / "Open in Sales Agent" (Paul 2026-12-18).
     The link appears nowhere else (not as text, not in meta, not in the cover email), and you never print or
     copy it: the renderer reads the file. Without the file the deck keeps both footer buttons above and the
     hero note has no button. Under the buttons every deck has one line: with the link "7 Tage unverbindlich testen (ohne
     Kreditkarte)." / "Try it for 7 days, no commitment (no credit card)."; without it, where the "Jetzt 7 Tage testen"
     button sits right above, "Unverbindlich und ohne Kreditkarte." / "No commitment, no credit card." so the offer does
     not read twice. The deck names no price (Paul 2026-12-21).
   - **`{{CSV_DATA}}`**: embed the sanitized `csv/output/` rows as an escaped JS string (`\r\n`
     line endings; quote any field containing a comma) so the Download button emits a real CSV
     offline — no server. Set `{{CSV_FILENAME}}` to `{client-slug}_prospects.csv`.
   - **The deck's descriptive texts are short and conversational** (Paul, 2026-10-13): "why they fit"
     (at most ~200 characters, one or two plain sentences), the signal lines, the segment intros and
     the method note. Concise and to the point, but keep what explains why the contact is relevant and
     the context we gathered about them. No warm-up line, no generic sector statement ("the industry
     is under pressure"), no stacked benefits. `check_messages.py` warns on a fit text over ~200. The
     message drafts keep their own rules (Step 6).
   - **Hero = hook, not manual.** `{{HERO_HEADLINE}}` short (≤ ~7 words), outcome-first, no jargon;
     `{{HERO_INTRO}}` 1–2 short sentences on what they *get* (ready-to-send outreach to the right
     people), never how the pipeline works. Intrigue, don't overwhelm with technical detail.
   - **A real lead list, never a "demo"** (2026-12-21; replaces the 2026-11-23 "lead sample" rule).
     `render_deck.py` adds a fixed note under the hero intro and sets the eyebrow and the tab title to "Lead-Liste" /
     "Lead list"; never write that note yourself. With `deck/link.txt` the note says it is their first real lead
     list, found to their criteria by the engine behind the Sales Agent, and already in their Sales Agent with all
     drafts; without it, that it is a real lead list found to their criteria by that engine. **Never "Demo"/"demo" for
     the list**, not in the deck, the footer, `deck.json`, the cover email or the hand-off, and not when the lead wrote
     "Demo" in their request: say "Lead-Liste" / "lead list" and, where the sentence has room, "echte Lead-Liste" /
     "real lead list". Never "Stichprobe", "Probe" or "sample" either: the list is real. "Demo" belongs to the meeting
     alone, and the deck's own copy has no room for it: the buttons say "Strategie-Call", the footer asks for no call.
     Only the cover email's call to action may name the meeting at length: "Strategie-Call mit Demo" / "strategy call
     with a demo".
     **The footer body is a teaser, never a call ask** (Paul 2026-12-15). `{{FOOTER_BODY}}` stays written per demo,
     fit to this requester's context and list, never hardcoded: 1–2 short sentences (Du-form in German) on what the
     Sales Agent adds to a list like this one: the list tuned closer to what they want, fresh every week with
     buying signals, phone numbers and more, and, if they want, outreach by email and LinkedIn. It never asks for
     or mentions a call or a meeting: the buttons under it carry that. Paul's example, to learn the register from,
     not to copy: "Diese Listen, nur noch besser auf deine Wünsche abgestimmt. Jede Woche frisch mit Kaufsignalen,
     Telefonnummern etc. Wenn du willst mit Outreach über E-Mail und LinkedIn." Don't turn it into a feature
     list or a product-demo pitch.
   - **Zero signals never show** (Paul, 2026-10-09). No "0 with a fresh buying signal" tile, and no
     hero, method-note, footer or segment line that states a zero or "no signal" count. A count of 1
     or more shows as usual. `render_deck.py` drops the tile, the zero count in a segment's meta line
     and any such sentence in the hero, method note and footer; write `approach_icp` as what the
     cards open with, not as the absence of a signal.
   - **Never name a third-party tool or data provider** anywhere in the rendered deck (no enrichment
     vendor, search/scrape provider, or phone/email finder). A signal's source link cites the
     *original publication* (press release, careers page, news outlet), not the tool that found it.
     A hiring signal links one posting (the employer's own ATS posting first, else
     `linkedin.com/jobs/view/<id>`), never a search or listing page, and claims only the role that
     posting shows. Date it from the posting itself (`datePosted`, or the "posted N ago" label counted
     back from the fetch date), never from a fetch tool's page date: on LinkedIn job pages that is a
     "similar jobs" card's date.
     The lead's own LinkedIn link is fine. Sanitize (7a) already strips provider labels — this keeps
     hand-written hero/footer/method copy clean too.
   - Language DE or EN (`{{LANG}}` + swap the `{{LBL_*}}` button labels). **German uses Du-form**
     (informal *du/dein*, not *Sie*), no em-dashes, start sentences with a pronoun. Keep it
     self-contained (one `<style>`, inline `<script>`).
3. **Google Sheet** (optional): formatted for review.

**Step 7c — Programmatic self-QA** (browser QA is often unavailable — never depend on a screenshot):
`references/qa_deck.py <out.html>` runs every check below and exits 1 on a failure.
assert card count == contact count; **zero unfilled `{{TOKEN}}` placeholders remain** in the HTML;
every signal card has a live source link + date; every card, signal cards too, has a non-empty
"why they fit" box; **zero empty fields / placeholders**; zero
em-dashes; one email + one LinkedIn draft per verified-email card (LinkedIn-only for `est-warn`
cards, email-only without a LinkedIn profile) within char caps. **Every address in the deck carries an `est-ok` badge with an
`email_status` of `valid` or `valid-risky`, or the `est-pub` badge with `published`, in the CSV it was built from**,
and only a `valid` address's badge may say verified — an address with any other verdict, or a
badge on a card with no address, is a build bug, not a styling choice. **No third-party tool / data-provider name** appears in the rendered text
(grep the visible copy for enrichment/search/scrape vendor names — none allowed; the lead's own
LinkedIn link is the only exception). **Read the sanitize report before shipping:** an address in
`emails_name_mismatch` is a wrong-person suspect the code would not drop on its own — confirm or
pull it by hand, and check that nothing in `emails_wrong_person` still appears in the deck. **No
address may appear on two cards** (two contacts sharing a mailbox means one of them gets a stranger's
mail; it happened at two companies in one demo, 2026-09-23). **German decks use Du-form** — flag any `Sie/Ihr/Ihnen`
formal-address forms in the deck's own copy (the drafts follow the message prompt's register).
**ICP-fit cards carry no dates:** the fit box and both drafts of every card without a kept signal
contain no full date (`2026-07-07`, `07.07.2026`, `7. Juli 2026`, `July 7, 2026`) and no month
followed by a year; a hit means a stale event slipped in, so rewrite that sentence from timeless
fit facts. **Hero is tight** — `{{HERO_HEADLINE}}` ≤ ~7 words and `{{HERO_INTRO}}` ≤ 2
sentences with no pipeline/sourcing detail. **The hero carries its note** and the footer body asks for or mentions no call (call, Anruf, Termin, Gespräch, meeting). **No "gratis", "kostenlos" or "free"** in `deck.json`'s copy (the drafts' free offers are exempt). **No "Demo", "Stichprobe" or "sample"** in the deck's own copy, tab title and buttons included (only hrefs, file names and the client's own name may carry it), and the hero note's with-link wording only with `deck/link.txt`. **No zero signal count** ("0 … signal") in the visible text.
Also assert the deck's plumbing survived templating: the
**Download-CSV button** (`id="dl"`) with a non-empty `CSV` string, the **footer CTA** (`.cta-btn`),
and the Expand-all toggle (`id="toggle"`) are all present, and the embedded CSV row count == card
count. **The buttons:** the booking link exactly once. Without `deck/link.txt` it is the main button and the trial
start the second, and the hero has no button; with the file, that link exactly twice, as the hero note's button and
the main button, the booking the second and no sign-up.
The trial line under the buttons exactly once, with the 7 days only when `deck/link.txt` exists (no second offer next to the trial button), and no price (a figure next to a currency, or "95 im Monat") in the
deck's own copy or the footer; the drafts are exempt.

### Output CSV Columns (post-sanitize; empty/internal columns auto-dropped)

```
name, first_name, last_name, location, headline, summary,
linkedin_url, email, company_name, job_title,
post_1_content, post_1_date, post_2_content, post_2_date,
generated_message, char_count, has_posts
```

Messages saved separately to `csv/output/messages.csv`. **Delivery is gated** — write the cover
email to a file; never send on the user's behalf without explicit go-ahead (`conventions.md` #12).
**The cover email never states a zero signal count** or that no signal was found (Paul, 2026-10-09):
with no signal card it talks about the fit and the drafts. `run_log.md` and `result.json` may still
give the count; they are internal. **Our cover message to the lead has one goal, the click** (Paul, 2026-10-13):
the link, the login, one teaser line and the CTA. No rundown of the contents; the deck does that. It calls the list "Lead-Liste" / "lead list", never "Demo" (see Step 7b).

---

## Quality Checklist (Before Delivering)

- [ ] Messages feel personal, not templated
- [ ] No profile info repetition
- [ ] No hook restates its signal (news, job ad, new role): it says what it means for them
- [ ] Clear value proposition in every message
- [ ] Proper formatting (line breaks, character count 320–450)
- [ ] Hook differs between contacts (no copy-paste structure)
- [ ] All data fields populated correctly
- [ ] Client-specific context incorporated

---

## Trigger Context

**Webhook (demo form):** Free demo trigger — user describes their ICP in a text prompt. An unattended webhook runs **gtm-demo-headless** (same steps, zero questions, fixed defaults). See Deployment.

**Stripe payment (full list):** After successful payment, run the full pipeline via the `pipeline` skill. See pipeline skill for orchestration.

---

## Deployment (headless webhook)

When a website form submits a prompt, the run is unattended and belongs to **`gtm-demo-headless`**
(`~/.claude/skills/gtm-demo-headless/SKILL.md`): same steps as this skill, every decision pre-made,
zero questions, `result.json` as the output contract. A thin runner is provided at
`~/.claude/skills/gtm-pipeline/_shared/deploy/run_demo.sh` (see `_shared/deploy/README.md`).

```bash
claude -p "/gtm-pipeline:demo-headless $PROMPT" --model sonnet --permission-mode acceptEdits
```

Use **this** skill when a person is present to answer: it may ask one clarifying question, and the
operator can override the defaults. Use the headless skill for webhooks, cron and any `claude -p`
run with nobody watching. Keep step logic in this file; the headless skill only overrides decision
points, so fixes here reach both.

---

## What's Missing (To Document)

- Stripe payment trigger integration (paid full-pipeline path)
- Queue/concurrency layer in front of the webhook runner (the runner itself is provided under `deploy/`)
