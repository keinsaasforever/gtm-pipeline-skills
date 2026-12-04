#!/usr/bin/env python3
"""
pb_email_finder.py — email enrichment via the PhantomBuster Email Finder (outside the email chain).

The PhantomBuster "Email Finder" phantom (emailChooser=phantombuster) resolves a
professional email from first name + last name + company domain, using PB's built-in
email waterfall (BetterContact et al.) under the hood. It is a *data* phantom — no
LinkedIn session cookie required.

Unlike FullEnrich / BetterContact / Pipe0 (direct JSON POST), this phantom reads its
input from a Google Sheet (`spreadsheetUrl`). This engine therefore:
  1. CREATES A FRESH blank spreadsheet for this run (so rows from different projects/
     runs never mix) and link-shares it read-only so PhantomBuster can read it,
  2. stages the input contacts into it,
  3. launches the phantom pointed at that sheet,
  4. polls the container to completion,
  5. fetches the result object, maps emails back by (first, last, domain),
  6. writes email / email_status / email_source / email_domain_check into an output CSV
     (all original columns preserved). PB grades no address, so email_status is always
     "UNGRADED" — which sanitize.py's standard policy DROPS. Verify a PB address before it
     ships to a lead, or ship it flagged as unverified,
  7. trashes the staging sheet (recoverable) on success — kept on failure or with
     --keep-staging.
(Legacy: pass --staging-spreadsheet-id to reuse one sheet's `pb_email_staging` tab.)

SKIP-IF-N/A CONTRACT (exit code 3): this engine is Priority 1 in the email waterfall,
but it is optional infrastructure. It exits 3 — a clean "not available, fall through to
the next provider" — when ANY prerequisite is missing:
  - PHANTOMBUSTER_API_KEY not set
  - gspread not importable / Google OAuth creds not found (GOOGLE_CLIENT_SECRET_FILE)
  - the fresh spreadsheet cannot be created
It also exits 3 when the phantom ran and FAILED: a non-zero container exit code, a run that did
not finish, or an `[error]` line in its log. On 2026-10-12 a run logged "You have no remaining
emails" and "Storage full", found 0 of 11, and this engine still exited 0 with "0 emails returned",
which reads as "PB looked and found nothing" and stops a demo's one-other-provider email step.
The caller (people-enrichment / demo) treats exit 3 as "skip, run FullEnrich next".
Exit 0 = ran (emails may or may not have been found). Exit 1 = hard error.

Domain-identity cross-check (conventions rule): a returned email whose domain does not
belong to the target company is DROPPED by default (not written), honouring the
people-enrichment MANDATORY cross-check. Use --keep-mismatch to override.

Usage:
    source "$HOME/.claude/skills/gtm-pipeline/_shared/resolve_env.sh"
    while IFS= read -r line; do export "$line"; done < <(grep -E '^(PHANTOMBUSTER_API_KEY|GOOGLE_CLIENT_SECRET_FILE|GOOGLE_AUTHORIZED_USER_FILE|PB_AGENT_EMAIL)=' "$GTM_ENV_PATH")
    python3 pb_email_finder.py \
        --input   csv/intermediate/contacts_filtered.csv \
        --output  csv/intermediate/contacts_pb_email.csv \
        --client-slug acme          # a fresh sheet is created automatically

Column names default to the GTM people schema (snake_case) and are all overridable.
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import requests

# ── PhantomBuster config ───────────────────────────────────────────────────

# Account-specific; do NOT rely on this default. Resolve via PB_AGENT_EMAIL in the
# env / _shared/local.md, or by phantom name "Email Finder" through the PB API/MCP.
# The value below is the keinsaas account's Email Finder agent, kept as a fallback.
DEFAULT_PB_EMAIL_AGENT_ID = "4895754995515269"

PB_INITIAL_WAIT = 180   # phantom needs ~3 min before results appear
PB_POLL_INTERVAL = 10
PB_POLL_TIMEOUT = 600
PB_BATCH_SIZE = 50
PB_STAGING_TAB = "pb_email_staging"


def pb_api(method, path, body, api_key):
    """PhantomBuster v2 API wrapper (matches _shared/phantombuster.md core helper)."""
    url = f"https://api.phantombuster.com/api/v2/{path}"
    headers = {"X-Phantombuster-Key-1": api_key}
    if method == "POST":
        headers["Content-Type"] = "application/json"
        resp = requests.post(url, headers=headers, json=body, timeout=30)
    else:
        resp = requests.get(url, headers=headers, timeout=30)
    if not resp.text.strip():
        return {}
    try:
        return resp.json()
    except ValueError:
        return {"_raw": resp.text}


# ── Domain-identity cross-check ─────────────────────────────────────────────

_SLD_SUFFIXES = {"co", "com", "net", "org", "gov", "ac", "edu", "mil"}


def clean_domain(raw):
    d = (raw or "").strip()
    d = re.sub(r"^https?://", "", d)
    d = re.sub(r"^www\.", "", d)
    return d.rstrip("/").lower()


def _extract_sld(domain):
    """Registrable-name label, ignoring TLD (handles multi-part like .co.uk)."""
    if not domain:
        return ""
    parts = domain.lower().split(".")
    if len(parts) < 2:
        return parts[0] if parts else ""
    if len(parts) >= 3 and parts[-2] in _SLD_SUFFIXES:
        return parts[-3]
    return parts[-2]


def email_domain_matches(email, company_domain, mail_domains=""):
    """Return match | subdomain | other_tld | mismatch | "".

    `other_tld` = same brand label, different TLD (brand.fr vs brand.no). That is usually a
    DIFFERENT legal entity in another country (measured 2026-09-17: PB returned
    first.last@brand.fr for a contact at brand.no), occasionally a real parent domain
    (group.com for groupproperties.se). It is never safe to auto-keep: callers drop it like a
    mismatch unless a human confirms the domain belongs to the target.

    `mail_domains` (the optional `email_domain` column, space-separated) are the company's other
    mail domains, each one tied to it by its own evidence: the imprint's address, or a domain that
    redirects to the website. The best verdict over the website domain and these wins. A supplier
    run (2026-10-12) lost a correct address because its site and its mail sat on different domains.
    """
    if not email or "@" not in email:
        return ""
    e = email.split("@", 1)[1].strip().lower()
    verdicts = [_domain_verdict(e, c) for c in map(clean_domain, [company_domain, *(mail_domains or "").split()]) if c]
    if not e or not verdicts:
        return ""
    return next(v for v in ("match", "subdomain", "other_tld", "mismatch") if v in verdicts)


def _domain_verdict(e, c):
    if e == c:
        return "match"
    if e.endswith("." + c):
        return "subdomain"
    e_sld, c_sld = _extract_sld(e), _extract_sld(c)
    if e_sld and c_sld and e_sld == c_sld:
        return "other_tld"
    return "mismatch"


# ── Google Sheets staging (gspread, OAuth) ─────────────────────────────────

def get_gspread_client():
    """Return an authorized gspread client, or None if unavailable (→ skip)."""
    try:
        import gspread
    except ImportError:
        print("N/A: gspread not installed; skipping PB email finder", file=sys.stderr)
        return None
    cred = os.getenv("GOOGLE_CLIENT_SECRET_FILE", "")
    token = os.getenv("GOOGLE_AUTHORIZED_USER_FILE", "")
    if not cred or not Path(cred).exists():
        print("N/A: GOOGLE_CLIENT_SECRET_FILE not set / not found; skipping PB email finder",
              file=sys.stderr)
        return None
    try:
        return gspread.oauth(
            credentials_filename=cred,
            authorized_user_filename=(token or None),
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ],
        )
    except Exception as e:
        print(f"N/A: Google OAuth failed ({e}); skipping PB email finder", file=sys.stderr)
        return None


def create_fresh_staging(gc, title, share_anyone):
    """Create a NEW blank spreadsheet for this run so rows from different projects
    never mix. Returns (spreadsheet, worksheet). Link-shares read-only if requested
    (PhantomBuster must be able to read the sheet — either via this link share or a
    Google connection configured in the PB dashboard)."""
    sh = gc.create(title)
    if share_anyone:
        try:
            sh.share(None, perm_type="anyone", role="reader")
        except Exception as e:
            print(f"    WARN: could not link-share staging sheet ({e}); "
                  f"PB may not be able to read it unless it's Google-connected")
    return sh, sh.sheet1


def open_staging_tab(sh):
    """Legacy path: reuse a caller-provided spreadsheet, in a dedicated scratch tab."""
    try:
        return sh.worksheet(PB_STAGING_TAB)
    except Exception:
        return sh.add_worksheet(title=PB_STAGING_TAB, rows=200, cols=6)


def write_staging_rows(ws, batch, cols):
    """Wipe the staging tab and write one batch as PB input rows."""
    ws.clear()
    header = ["firstName", "lastName", "companyName", "companyWebsite"]
    rows = [header]
    for c in batch:
        rows.append([
            str(c.get(cols["first"], "")).strip(),
            str(c.get(cols["last"], "")).strip(),
            str(c.get(cols["company"], "")).strip(),
            clean_domain(c.get(cols["domain"], "")),
        ])
    ws.update(values=rows, range_name="A1")


# ── PhantomBuster launch / poll / fetch ────────────────────────────────────

def launch_email_finder(spreadsheet_url, csv_name, line_count, agent_id, api_key):
    argument = json.dumps({
        "csvName": csv_name,
        "emailChooser": "phantombuster",
        "spreadsheetUrl": spreadsheet_url,
        "firstNameColumn": "firstName",
        "lastNameColumn": "lastName",
        "domainNameColumn": "companyWebsite",
        "companyNameColumn": "companyName",
        "customSpreadsheet": True,
        "numberOfLinesPerLaunch": line_count,
    })
    resp = pb_api("POST", "agents/launch", {"id": agent_id, "argument": argument}, api_key)
    return resp.get("containerId")


def wait_for_container(container_id, api_key):
    """The container as `containers/fetch` last returned it (`status`, `exitCode`, `endType`)."""
    print(f"    container {container_id} — waiting {PB_INITIAL_WAIT}s before polling...")
    time.sleep(PB_INITIAL_WAIT)
    elapsed = 0
    resp = {}
    while elapsed < PB_POLL_TIMEOUT:
        resp = pb_api("GET", f"containers/fetch?id={container_id}", None, api_key)
        if resp.get("status") and resp["status"] not in ("starting", "running"):
            return resp
        time.sleep(PB_POLL_INTERVAL)
        elapsed += PB_POLL_INTERVAL
    return resp


def phantom_failure(container, log):
    """Why the phantom run failed, or "" if it finished cleanly. A quota hit still ends with
    status `finished` and an empty result, so the exit code and the log's `[error]` lines are what
    tell it apart from a run that simply found nothing."""
    errors = [line.split("]", 1)[1].strip(" ❌") for line in log.splitlines() if line.startswith("[error]")]
    status, code = container.get("status"), container.get("exitCode")
    if errors or status != "finished" or code not in (0, None):
        return "; ".join(errors) or f"status={status} exitCode={code} endType={container.get('endType')}"
    return ""


def _walk_for_emails(obj, hits):
    if isinstance(obj, dict):
        email = (obj.get("email") or obj.get("professionalEmail")
                 or obj.get("bestEmail") or obj.get("workEmail"))
        if email:
            hits.append({
                "firstName": (obj.get("firstName") or obj.get("first_name") or "").strip(),
                "lastName": (obj.get("lastName") or obj.get("last_name") or "").strip(),
                "domain": clean_domain(obj.get("companyWebsite") or obj.get("domain")
                                       or obj.get("companyDomain") or ""),
                "email": str(email).strip(),
            })
        for v in obj.values():
            _walk_for_emails(v, hits)
    elif isinstance(obj, list):
        for item in obj:
            _walk_for_emails(item, hits)


def fetch_email_results(container_id, log, api_key):
    hits = []
    resp = pb_api("GET", f"containers/fetch-result-object?id={container_id}", None, api_key)
    raw = resp.get("resultObject")
    if raw:
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else raw
            _walk_for_emails(parsed, hits)
        except (ValueError, TypeError) as e:
            print(f"    WARN: could not parse resultObject ({e}); trying output log")
    if hits:
        return hits
    # Fallback: scrape the console log for emails (loses name/domain mapping).
    if log:
        pat = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
        for line in log.splitlines():
            for m in pat.findall(line):
                hits.append({"firstName": "", "lastName": "", "domain": "", "email": m.strip()})
    return hits


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Priority-1 email enrichment via PhantomBuster Email Finder")
    ap.add_argument("--input", required=True, help="Input contacts CSV")
    ap.add_argument("--output", required=True, help="Output CSV (original columns + email fields)")
    ap.add_argument("--staging-spreadsheet-id", default="",
                    help="OPTIONAL legacy mode: reuse an existing sheet (scratch tab `pb_email_staging`). "
                         "Default is to CREATE A FRESH blank spreadsheet per run so rows from different "
                         "projects/runs never mix.")
    ap.add_argument("--client-slug", default="",
                    help="Used in the fresh staging sheet's title so runs are identifiable")
    ap.add_argument("--share-anyone", dest="share_anyone", action="store_true", default=True,
                    help="Link-share the fresh sheet read-only so PhantomBuster can read it (default: on)")
    ap.add_argument("--no-share", dest="share_anyone", action="store_false",
                    help="Do NOT link-share (use only if PB reads your Drive via a Google connection)")
    ap.add_argument("--keep-staging", action="store_true",
                    help="Keep the fresh staging sheet after the run (default: trash it on success)")
    ap.add_argument("--agent-id", default=os.getenv("PB_AGENT_EMAIL", DEFAULT_PB_EMAIL_AGENT_ID),
                    help="PB Email Finder agent ID (default: PB_AGENT_EMAIL env or keinsaas fallback)")
    ap.add_argument("--first-col", default="first_name")
    ap.add_argument("--last-col", default="last_name")
    ap.add_argument("--company-col", default="company_name")
    ap.add_argument("--domain-col", default="company_domain")
    ap.add_argument("--email-col", default="email")
    ap.add_argument("--status-col", default="email_status")
    ap.add_argument("--domain-check-col", default="email_domain_check",
                    help="Column for the domain-identity verdict (match/subdomain/other_tld)")
    ap.add_argument("--source-col", default="email_source")
    ap.add_argument("--batch-size", type=int, default=PB_BATCH_SIZE)
    ap.add_argument("--keep-mismatch", action="store_true",
                    help="Keep emails whose domain does not match the company (default: drop)")
    args = ap.parse_args()

    cols = {"first": args.first_col, "last": args.last_col,
            "company": args.company_col, "domain": args.domain_col}

    api_key = os.getenv("PHANTOMBUSTER_API_KEY", "")
    if not api_key:
        print("N/A: PHANTOMBUSTER_API_KEY not set; skipping PB email finder", file=sys.stderr)
        return 3

    gc = get_gspread_client()
    if gc is None:
        return 3  # reason already printed; caller falls through to FullEnrich

    with open(args.input, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("No input rows; nothing to do.")
        return 0

    # PB Email Finder needs first + last + domain. Rows missing any are left blank
    # (they fall through to the next provider in the waterfall). Rows that ALREADY have an
    # email are never staged: PB bills per email found, and the write-back below skips them
    # anyway, so sending them is paying twice for a value we discard.
    eligible = [r for r in rows
                if str(r.get(cols["first"], "")).strip()
                and str(r.get(cols["last"], "")).strip()
                and clean_domain(r.get(cols["domain"], ""))
                and not str(r.get(args.email_col, "")).strip()]
    print(f"PB Email Finder: {len(eligible)}/{len(rows)} rows eligible "
          f"(have name + domain)")
    if not eligible:
        _write_output(rows, args)
        return 0

    # Staging surface: fresh blank spreadsheet per run (default) OR a reused sheet.
    fresh = not args.staging_spreadsheet_id
    if fresh:
        title = "gtm-pb-email-staging " + (args.client_slug + " " if args.client_slug else "") \
                + date.today().isoformat()
        try:
            sh, staging_ws = create_fresh_staging(gc, title, args.share_anyone)
        except Exception as e:
            print(f"N/A: could not create staging spreadsheet ({e}); skipping PB email finder",
                  file=sys.stderr)
            return 3
        print(f"Created fresh staging sheet: {title} (id={sh.id})")
    else:
        try:
            sh = gc.open_by_key(args.staging_spreadsheet_id)
        except Exception as e:
            print(f"N/A: cannot open staging spreadsheet ({e}); skipping PB email finder",
                  file=sys.stderr)
            return 3
        staging_ws = open_staging_tab(sh)

    batches = [eligible[i:i + args.batch_size] for i in range(0, len(eligible), args.batch_size)]
    result_map = {}   # (first, last, domain) -> email
    name_map = {}     # (first, last) -> email  (fallback when domain differs)
    run_ok = True

    for bi, batch in enumerate(batches, 1):
        print(f"  [{bi}/{len(batches)}] staging {len(batch)} rows, launching agent...")
        try:
            write_staging_rows(staging_ws, batch, cols)
            url = (f"https://docs.google.com/spreadsheets/d/{sh.id}"
                   f"/edit?gid={staging_ws.id}#gid={staging_ws.id}")
            csv_name = f"gtm_emails_{date.today().isoformat()}_b{bi}"
            container_id = launch_email_finder(url, csv_name, len(batch), args.agent_id, api_key)
            if not container_id:
                print(f"    WARN: launch failed for batch {bi}; skipping batch")
                continue
            container = wait_for_container(container_id, api_key)
            log = pb_api("GET", f"agents/fetch-output?id={args.agent_id}&containerId={container_id}",
                         None, api_key).get("output", "") or ""
            failed = phantom_failure(container, log)
            if not failed:
                hits = fetch_email_results(container_id, log, api_key)
                print(f"    [{bi}/{len(batches)}] {len(hits)} emails returned")
        except Exception as e:
            print(f"    WARN: batch {bi} failed ({e}); continuing")
            run_ok = False
            continue
        if failed:  # quota, storage or a crash: every later batch would fail the same way
            print(f"N/A: the phantom run failed ({failed}); skipping PB email finder", file=sys.stderr)
            if fresh and not args.keep_staging:
                try:
                    gc.del_spreadsheet(sh.id)  # nothing to inspect in it: the log says why
                except Exception as e:
                    print(f"WARN: could not trash staging sheet ({e}); delete manually: "
                          f"https://docs.google.com/spreadsheets/d/{sh.id}")
            return 3
        for h in hits:
            k = (h["firstName"].lower(), h["lastName"].lower(), clean_domain(h["domain"]))
            result_map[k] = h["email"]
            if h["firstName"] and h["lastName"]:
                name_map.setdefault((h["firstName"].lower(), h["lastName"].lower()), h["email"])

    found = match = subdomain = mismatch = 0
    for r in rows:
        if str(r.get(args.email_col, "")).strip():
            continue  # already has an email — don't overwrite
        first = str(r.get(cols["first"], "")).strip().lower()
        last = str(r.get(cols["last"], "")).strip().lower()
        dom = clean_domain(r.get(cols["domain"], ""))
        email = result_map.get((first, last, dom)) or name_map.get((first, last))
        if not email:
            continue
        flag = email_domain_matches(email, r.get(cols["domain"], ""), r.get("email_domain", ""))
        if flag in ("mismatch", "other_tld") and not args.keep_mismatch:
            mismatch += 1
            continue  # wrong company (or another country's entity); next provider may do better
        r[args.email_col] = email
        # PB returns NO deliverability grade (measured: 312 rows, no status/score/catch-all field),
        # so the status column says exactly that. Writing the domain verdict here instead — the old
        # behaviour — made sanitize.py drop every PB email, since "match" is not a deliverability
        # status in EMAIL_POLICIES. The domain verdict goes to its own column.
        r[args.status_col] = "UNGRADED"
        r[args.domain_check_col] = flag or "unknown"
        r[args.source_col] = "phantombuster"
        found += 1
        if flag == "match":
            match += 1
        elif flag == "subdomain":
            subdomain += 1

    _write_output(rows, args)
    print(f"\nPB Email Finder done: {found} emails written "
          f"(match={match}, subdomain={subdomain}, dropped_mismatch={mismatch}). "
          f"Remaining rows without an email fall through to FullEnrich.")

    # Clean up the fresh staging sheet (recoverable — moves to Drive trash). Kept on
    # failure so it can be inspected, or when --keep-staging is set.
    if fresh:
        sheet_url = f"https://docs.google.com/spreadsheets/d/{sh.id}"
        if args.keep_staging or not run_ok:
            why = "--keep-staging" if args.keep_staging else "a batch failed — kept for inspection"
            print(f"Staging sheet retained ({why}): {sheet_url}")
        else:
            try:
                gc.del_spreadsheet(sh.id)
                print("Staging sheet trashed (recoverable in Drive trash).")
            except Exception as e:
                print(f"WARN: could not trash staging sheet ({e}); delete manually: {sheet_url}")
    return 0


def _write_output(rows, args):
    fieldnames = list(rows[0].keys())
    for c in (args.email_col, args.status_col, args.source_col, args.domain_check_col):
        if c not in fieldnames:
            fieldnames.append(c)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})
    print(f"Wrote {len(rows)} rows → {args.output}")


if __name__ == "__main__":
    sys.exit(main())
