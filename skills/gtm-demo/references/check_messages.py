"""Check csv/intermediate/messages.json against the message rules before building anything.
python3 check_messages.py   (from {client-slug}-gtm/) — prints CLEAN or the list of problems, then any "why they fit"
over ~200 characters (SKILL.md Step 7b, deck copy) as a warning."""
import os
import re
from collections import Counter
from common import contacts, deck_config, has_address, is_li, messages, signals

cfg, msgs, errs, warns, hooks = deck_config(), messages(), [], [], []
INFORMAL = re.compile(r"\b(du|dich|dir|dein\w*|euch|euer\w*)\b", re.I)
FORMAL = re.compile(r"(?<=[a-zäöüß,] )(Sie|Ihnen|Ihre?[mnrs]?)\b")  # mid-sentence only: a capital at sentence start can be "they"
BANNED = re.compile(r"linkedin|phantom|fullenrich|pipe0|bettercontact|kitt|firecrawl|gefunden|revolution|gamechanger", re.I)
# the hook says what a signal means for them, never the signal itself (Step 6): a hook that names a job ad, or whose
# words are mostly its signal's summary, restates it
HIRING = re.compile(r"\b(is|are)\s+hiring\b|\bhiring an?\b|\bsuch(t|en|st)\b(\s+\S+){0,3}?\s+(eine?[nrs]?|Verstärkung)\b", re.I)
WORD = re.compile(r"[^\W\d_]{4,}")
FILLER = {"wenn", "eine", "einen", "einer", "eines", "dass", "auch", "sind", "ihre", "ihren", "ihrer", "ihnen", "gerade",
          "with", "that", "this", "your", "their", "from", "have", "when", "just"}


def restates(hook, summary):
    words = {w.lower() for w in WORD.findall(hook)} - FILLER
    return len(words) >= 4 and len(words & {w.lower() for w in WORD.findall(summary)}) >= len(words) / 2


sigs = signals() if os.path.exists("csv/intermediate/signals.csv") else {}
# a first message never asks for a call or meeting (Step 6): the CTA offers something free instead
CALL_ASK = re.compile(r"\b(termin\w*|telefon\w*|gespräch\w*|austausch|meeting\w*|call|calls|zoom|kurz sprechen|hop on|jump on)\b", re.I)
for c in contacts():
    key, who = c["linkedin_profile_url"], c["company_name"]
    m = msgs.get(key)
    if not m:
        errs.append(f"{who}: no message"); continue
    lang, reg, first_hook = m["lang"].lower(), m.get("register", ""), len(hooks)
    text = " ".join(str(v) for k, v in m.items() if k not in ("why_they_fit", "job_title"))
    names = {c["last_name"].strip(), c["first_name"].strip()}
    for k in ("li_p1", "email_p1"):
        if m.get(k):
            first = m[k].split("\n", 1)[0]
            # a short form of the first name counts too ("Hi Josh," for Joshua), 3+ letters
            short, fn = (re.findall(r"\w+", first.lower()) or [""])[-1], c["first_name"].strip().lower()
            nick = len(min(short, fn, key=len)) >= 3 and (fn.startswith(short) or short.startswith(fn))
            if not first.endswith(",") or not (nick or any(n and n in first for n in names)): errs.append(f"{who}: {k} greeting '{first}'")
    if re.search("[–—]", text): errs.append(f"{who}: dash")
    if "!" in text: errs.append(f"{who}: exclamation")
    if BANNED.search(text): errs.append(f"{who}: banned word {BANNED.search(text).group()}")
    if lang == "de" and reg == "sie" and INFORMAL.search(text): errs.append(f"{who}: informal '{INFORMAL.search(text).group()}' in a Sie draft")
    if lang == "de" and reg == "du" and FORMAL.search(text): errs.append(f"{who}: formal '{FORMAL.search(text).group()}' in a Du draft")
    if (fit := len(m.get("why_they_fit", ""))) > 200: warns.append(f"{who}: why_they_fit {fit} > ~200")
    if is_li(key):
        li = len(m["li_p1"]) + 2 + len(m["li_p2"])  # the blank line between the paragraphs counts, sanitize caps the joined text
        if li > 400: errs.append(f"{who}: LinkedIn {li} > 400")
        li_cta = re.split(r"(?<=[.?])\s+", m["li_p2"].strip())[-1]
        if not li_cta.endswith("?"): errs.append(f"{who}: LinkedIn CTA is not a question")
        if CALL_ASK.search(li_cta): errs.append(f"{who}: LinkedIn CTA asks for a call '{CALL_ASK.search(li_cta).group()}'")
        li_hook = m["li_p1"].split("\n", 1)[-1]
        hooks.append(("li", li_hook))
    else:  # no profile: the email is the only draft
        li, li_hook = 0, None
        if m.get("li_p1") or m.get("li_p2"): errs.append(f"{who}: LinkedIn draft without a LinkedIn profile")
        if not has_address(c): errs.append(f"{who}: no LinkedIn profile and no kept address, nothing to send")
    if has_address(c):
        if not all(m.get(k) for k in ("email_subject", "email_p1", "email_p2", "email_p3")): errs.append(f"{who}: email draft missing"); continue
        signoff = cfg["signoff"][lang]
        if not m["email_p3"].endswith("\n" + signoff): errs.append(f"{who}: sign-off != {signoff!r}")
        if len(m["email_subject"]) > 60: errs.append(f"{who}: subject > 60")
        hook, cta = m["email_p1"].split("\n", 1)[-1], m["email_p3"][: -len("\n" + signoff)]
        body = len(hook) + 2 + len(m["email_p2"]) + 2 + len(cta)  # blank lines count: sanitize caps the joined text at 530
        if not 320 <= body <= 450: errs.append(f"{who}: email body {body} not in 320-450")
        if li >= len(m["email_p1"]) + len(m["email_p2"]) + len(m["email_p3"]): errs.append(f"{who}: LinkedIn not shorter than email")
        if li_hook and hook.strip() == li_hook.strip(): errs.append(f"{who}: LinkedIn hook copies the email hook")
        if not cta.rstrip().endswith("?"): errs.append(f"{who}: email CTA is not a question")
        if CALL_ASK.search(cta): errs.append(f"{who}: email CTA asks for a call '{CALL_ASK.search(cta).group()}'")
        hooks.append(("email", hook))
    elif m.get("email_subject") or m.get("email_p1"):
        errs.append(f"{who}: email draft on a card without a kept address")
    summary = (sigs.get(c["company_domain"]) or {}).get("summary", "")
    for ch, h in hooks[first_hook:]:
        if HIRING.search(h): errs.append(f"{who}: {ch} hook names a job ad '{HIRING.search(h).group()}'; say what it means for them")
        elif summary and restates(h, summary): errs.append(f"{who}: {ch} hook restates the signal; say what it means for them")
for ch in ("email", "li"):
    for p, n in Counter(" ".join(h.split()[:3]) for c_, h in hooks if c_ == ch).items():
        if n > 2: errs.append(f"{ch} opening '{p}' used {n}x")
print("CLEAN" if not errs else "ERRORS:\n  " + "\n  ".join(errs))
if warns: print("DECK COPY OVER TARGET (shorten):\n  " + "\n  ".join(warns))
