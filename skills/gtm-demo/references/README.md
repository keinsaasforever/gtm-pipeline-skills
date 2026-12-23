# gtm-demo references — the scripts every demo run used to rewrite

Copy nothing: run them in place from `{client-slug}-gtm/`, e.g.
`python3 ~/.claude/skills/gtm-demo/references/check_messages.py`. They are one demo run's scripts (2026-09-24),
generalized; two earlier runs each hand-wrote the same five scripts. `python3 test_references.py` checks them end to end.

| Step | Script | Reads | Writes |
|---|---|---|---|
| 3 | `bc_search.py <name> <body.json>` | a BetterContact Lead Finder body | `csv/intermediate/raw/bc_<name>.json` |
| 5 | `fe_enrich.py <in.csv> <out.csv>` | rows Kitt found nothing for (optional `email_domain`: the company's mail domain(s), space-separated) | same rows + FE address |
| 6 | `check_messages.py` | contacts + `messages.json` + `deck.json` | CLEAN / problems |
| 7a | `build_output.py` | contacts + `signals.csv` + `messages.json` + `deck.json` | `csv/output/*.csv`, `deck_data.json`, `sanitize_report.json` |
| 7b | `render_deck.py <out.html>` | `deck_data.json` + `deck.json` + `../deck_template.html` | the deck |
| 7c | `qa_deck.py <out.html>` | the deck + the above | PASS / FAIL (exit 1) |

## Data contract

**`csv/intermediate/contacts_enriched.csv`** — one row per card, after the Kitt gate (Step 5). Required:
`company_name, company_domain, segment, full_name, first_name, last_name, linkedin_profile_url, email,
email_status, country`. Optional `email_domain`: the company's mail domain(s) when its own evidence ties them to it
(imprint address, a domain that redirects to the website); the domain check accepts them (SKILL.md Step 5).
`segment` is a key from `deck.json`; `country` is display text in the deck's
language ("Deutschland"). An address ships only with `email_status` `valid`, `valid-risky` or `published` (Kitt said
`unknown`, the organisation's own site prints it next to the name; `email_source` holds that page's URL, SKILL.md Step 5).

**`csv/intermediate/signals.csv`** — signal-search output after scoring: `company_domain`, `scoredSignals`
(JSON list; the first item is the kept signal: `date` YYYY-MM-DD, `summary` in the deck language,
`source_url` = the article itself). `[]` = ICP-fit card.

**`csv/intermediate/messages.json`** — keyed by `linkedin_profile_url`:
```json
{"https://www.linkedin.com/in/…": {
  "job_title": "CTO", "why_they_fit": "timeless fit facts + the role, deck language",
  "contact_label": "", "lang": "de", "register": "sie", "cta_variant": "A",
  "email_subject": "…", "email_p1": "Guten Tag Herr X,\nhook", "email_p2": "bridge + offer",
  "email_p3": "CTA\nViele Grüße\nName", "li_p1": "Guten Tag Herr X,\nhook", "li_p2": "offer + CTA"}}
```
No kept address → the four `email_*` fields are empty. `why_they_fit` is deck copy: at most ~200 characters, one or
two plain sentences (SKILL.md Step 7b); `check_messages.py` warns above that. Every card shows it, a signal card
below its signal. `contact_label` (optional) is the card's label for the
person, what the evidence supports ("Spirits buyer", "Partner"); empty → "Entscheider" / "Decision-maker". When any
card carries one, the first stat tile counts "Ansprechpartner" / "named contacts" instead of decision-makers.
**A contact without a LinkedIn profile** (common with owners of small local businesses) has the page that names the
person in `linkedin_profile_url` (imprint, contact page, article), in both files. The card links that page and ships the
email draft only: it needs a kept address, and `li_p1` / `li_p2` stay empty. In the output CSV `linkedin_url` is empty and
`source_url` holds the page. Two people named on one page: add `#lastname` to each link, the key must be unique. Never copy these scripts into a demo folder for it.
Both CTA variants are yes/no questions offering something free (`A` and `B` offer different things); none asks for a call (SKILL.md Step 6).

**`context/deck.json`** — the deck's own copy:
```json
{"lang": "de", "client_name": "Acme", "client_slug": "acme",
 "hero_headline": "≤ 7 words", "hero_intro": "≤ 2 sentences, what they get",
 "stat4": {"n": "3", "label": "Branchen"}, "org_plural": "optional, what the segment line counts: \"Kommunen\", \"charities\" (default Unternehmen / companies)",
 "segments": [{"key": "machinery", "title": "Maschinenbau", "intro": "who they are, who decides"}],
 "approach_signal": "…", "approach_icp": "…", "method_note": "…",
 "footer_headline": "…", "footer_body": "1-2 short sentences: a teaser of what the Sales Agent adds to a list like this, never a call", "footer_meta": "Erstellt für Acme von keinsaas · Monat Jahr",
 "signoff": {"de": "Viele Grüße\nName", "fr": "Meilleures salutations\nName"}}
```
The booking link and its label ("Strategie-Call buchen" / "Book a strategy call"; an old deck.json's `cta_label` is ignored)
are fixed in `render_deck.py` (keinsaas's, always), and so are the hero note and the trial line under the buttons, in
every deck (the trial line short without `deck/link.txt`, where the trial button sits above it); the deck names no price.
`qa_deck.py` fails on "demo", "Stichprobe" or "sample" in the deck's own copy. Labels exist for `de` and `en`.
**`deck/link.txt`** (optional, one line): the requester's own workspace link (`https://sales.keinsaas.com/open/<token>`).
With it the main button and the hero note's button open that workspace and the booking becomes the outlined second,
with no trial start; `qa_deck.py` checks its shape and that it appears exactly twice, as those two buttons. Never print it. The env var
`SALES_AGENT_ORIGIN` (default `https://sales.keinsaas.com`) changes the link's origin, only for a test on a preview.
**Zero signals never show:** a segment without a signal card drops the signal count from its meta line; with no
signal card in the whole deck, `render_deck.py` also leaves out the signal stat tile and any sentence in the hero,
method note or footer that states a zero or "no" signal count. `qa_deck.py` fails on a "0 … signal" text.
