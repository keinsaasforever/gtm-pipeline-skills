"""gtm-demo Step 7c self-QA on the rendered deck. python3 qa_deck.py <deck.html> (from {client-slug}-gtm/).
Prints PASS or every failed check; exits 1 on failure."""
import csv, html, io, json, re, sys
from common import KEPT, ORIGIN, deck_config, demo_link, is_li

cfg = deck_config()
page = open(sys.argv[1], encoding="utf-8").read()
data = json.load(open("csv/intermediate/deck_data.json", encoding="utf-8"))
report = json.load(open("csv/intermediate/sanitize_report.json", encoding="utf-8"))
fails = []
check = lambda ok, msg: ok or fails.append(msg)
MONTHS = ("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|January|February|March|"
          "May|June|July|October|December")
DATE = re.compile(rf"\b20\d\d-\d\d-\d\d\b|\b\d{{1,2}}[./]\d{{1,2}}[./]20\d\d\b|\b\d{{1,2}}\.? ({MONTHS}) 20\d\d|({MONTHS}) (\d{{1,2}}, )?20\d\d")

cards = re.findall(r'<details class="lead">(.*?)</details>', page, re.S)
check(len(cards) == len(data), f"cards {len(cards)} != deck_data rows {len(data)}")
check(not re.findall(r"\{\{[A-Z0-9_]+\}\}", page), "unfilled {{TOKEN}} placeholders")
visible = html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", page, flags=re.S))
check(not re.search("[–—]", visible), "en/em dash in visible text")
# within one line: a segment's "· 0 with email" must not read on into the next card's "Signal" tag
zero = re.search(r"\b(?:0|zero|null)\b[^.!?\d\n]{0,40}signal", visible, re.I)
check(not zero, f"zero signal count shown: {zero and zero.group()!r}")
unnamed = visible
for d in data:  # a contact's own name is no provider (someone may be called Clay)
    unnamed = unnamed.replace(d["full_name"], " ")
vendor = re.search(r"\b(kitt|trykitt|fullenrich|bettercontact|phantombuster|pipe0|parallel\.ai|firecrawl|apollo|crustdata|amplemarket|clay)\b", unnamed, re.I)
check(not vendor, f"provider name visible: {vendor and vendor.group()}")
phone = re.search(r"\b(?:tel|telefon|phone|mobil|mobile)\b[.:]*\s*[+(]?\d[\d ()/-]{5,}", visible, re.I)
check(not phone and 'href="tel:' not in page, f"phone number on the deck: {phone and phone.group()!r}")
check(not re.search("phone|telefon", cfg["stat4"]["label"], re.I), "phone numbers as a headline number")
# the deck's own copy never sounds cheap (Paul 2026-12-18); the drafts' free offers are theirs, so only deck.json's copy
own_copy = " ".join([cfg.get(k, "") for k in ("hero_headline", "hero_intro", "approach_signal", "approach_icp", "method_note",
                     "footer_headline", "footer_body", "footer_meta")]
                    + [s.get(k, "") for s in cfg["segments"] for k in ("title", "intro")] + [cfg["stat4"]["label"]])
cheap = re.search(r"\b(?:gratis|kostenlos\w*|kostenfrei\w*|free)\b", own_copy, re.I)
check(not cheap, f"'free' wording in the deck's own copy: {cheap and cheap.group()!r}")
# the list is never a "demo", "Stichprobe" or "sample" (2026-12-21): all copy around the cards, the tab title and the buttons included.
# Hrefs and file names are attributes, not text; the client's own name may say demo. demonstrieren / Demokratie / democratic are other words.
chrome = html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", re.sub(r'<details class="lead">.*?</details>', " ", page, flags=re.S), flags=re.S))
demo = re.search(r"demo(?!kra|cra|nstr|grap|skop)\w*|stichprobe|\bsamples?\b|\bprobe", chrome.replace(cfg["client_name"], " "), re.I)
check(not demo, f"demo/sample wording in the deck's own copy: {demo and demo.group()!r}")
# keyed by person: a company can have several cards
by_dom = {(d["company_domain"], d["full_name"]): d for d in data}
mails = []
for c in cards:
    d = by_dom[(re.search(r'class="lead-domain" href="https://([^"]+)"', c).group(1),
                html.unescape(re.search(r'class="cname"><strong>(.*?)</strong>', c).group(1)))]
    name, sig = d["company_name"], "sig-hot" in c
    check(sig == (d["group"] == "signal"), f"{name}: signal box vs data")
    check(re.search(r'class="signal sig-fit"><div class="siglabel">[^<]+</div><div class="sigtext">\s*\S', c),
          f"{name}: no why-they-fit text")  # signal cards too: the signal says why now, the fit says why them
    if sig:
        src = re.search(r'class="sigsrc" href="(https?://[^"]+)"[^>]*>(.*?)</a>', c, re.S)
        check(src and re.search(r"20\d\d", src.group(2)), f"{name}: signal without live link + date")
    else:
        check(not DATE.search(html.unescape(re.sub(r"<[^>]+>", " ", c))), f"{name}: a date on an ICP-fit card")
    badge = re.search(r'<span class="est (est-\w+)">([^<]*)</span>', c)
    # only Kitt's "valid" may say verified: a catch-all or a published address was never confirmed
    check(d["email_status"] == "valid" or not (badge and re.search("verifi", badge.group(2), re.I)),
          f"{name}: badge claims verified for a {d['email_status'] or 'missing'} address")
    if 'class="cmail"' in c:
        want = "est-pub" if d["email_status"] == "published" else "est-ok"
        check(d["email_status"] in KEPT and badge and badge.group(1) == want, f"{name}: address without a kept verdict / {want} badge")
        n_li = int(is_li(d["linkedin_url"]))  # without a profile the card ships the email draft only
        check(c.count('<span class="ml">LinkedIn</span>') == n_li and len(re.findall(r'<div class="msg-sub"><span class="ml">', c)) == 1,
              f"{name}: needs exactly one email + {n_li} LinkedIn draft(s)")
        mails.append(d["email"].lower())
    else:
        check(not d["email"] and is_li(d["linkedin_url"]) and "est est-warn" in c and c.count('<span class="ml">') == 1, f"{name}: no-address card must be LinkedIn-only")
check(len(mails) == len(set(mails)), "one address on two cards")
check(not report.get("emails_wrong_person"), f"wrong-person addresses: {report.get('emails_wrong_person')}")
if report.get("emails_name_mismatch"):
    print("REVIEW by hand (name mismatch):", report["emails_name_mismatch"])
if cfg["lang"] == "de":  # the deck's own copy is Du-form; drafts follow their own register
    own = visible
    parts = {p for d in data for k in ("email_subject", "email_p1", "email_p2", "email_p3", "li_p1", "li_p2",
             "why_they_fit", "signal_text") for p in (d.get(k) or "").split("\n") if p}
    for part in sorted(parts, key=len, reverse=True):  # longest first: one draft's CTA can sit inside another's line
        own = own.replace(part, " ")
    formal = re.findall(r".{0,30}\b(?:Sie|Ihnen|Ihre?[mnrs]?)\b.{0,20}", own)
    check(not formal, f"formal address in deck copy: {formal[:3]}")
hero = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
check(hero and len(html.unescape(re.sub(r"<[^>]+>", "", hero.group(1))).split()) <= 7, "hero headline > 7 words")
check(cfg["hero_intro"].count(". ") <= 1, "hero intro > 2 sentences")
call = re.search(r"\b(?:\w*gespräch|\w*call|anruf|termin|meeting)\w*", cfg["footer_body"], re.I)  # the buttons carry the call; not "telefon"
check(not call, f"footer body asks for or mentions a call: {call and call.group()!r}")
foot = re.search(r"</h2>\s*<p>(.*?)</p>", page[page.rindex("<footer"):], re.S)  # render_deck drops a sentence with "no ... signal"
check(foot and foot.group(1).strip(), "footer body is empty after rendering")
check('id="dl"' in page and 'id="toggle"' in page and 'class="cta-btn' in page, "plumbing missing (dl / toggle / cta-btn)")
link, book = demo_link(), "https://calendar.google.com/calendar/appointments/"
note = re.search(r'class="disclaimer">(.*?)</p>', page)
check(note, "hero note missing")
# the with-link note says the list already sits in their Sales Agent, which is true only with the link
check(bool(note and re.search(r"mit allen Entwürfen|drafts included", note.group(1))) == bool(link), "the hero note's wording does not fit deck/link.txt")
main = re.search(r'<a class="cta-btn" href="([^"]*)"', page)
alt = re.search(r'<a class="cta-btn cta-alt" href="([^"]*)"', page)
hero_btn = re.findall(r'<a class="cta-btn cta-hero" href="([^"]*)"', page)
if link:  # the requester's own workspace is the main button, the booking the second, and no sign-up beside them
    check(main and main.group(1) == link, "the main button is not deck/link.txt's link")
    check(hero_btn == [link], "the hero note's button is not deck/link.txt's link")
    check(alt and alt.group(1).startswith(book), "the second button is not the booking")
    check("sales.keinsaas.com/signup" not in page, "a sign-up button beside the workspace link")
else:
    check(main and main.group(1).startswith(book), "the booking button is missing")
    check(alt and "sales.keinsaas.com/signup" in alt.group(1), "the trial-start button (/signup) is missing")
    check(not hero_btn, "a hero button without deck/link.txt")
hosts = {"sales.keinsaas.com", ORIGIN.split("://", 1)[-1]}  # bare text counts too, and the live host on a preview test
check(sum(page.count(h + "/open/") for h in hosts) == (2 if link else 0), "a workspace link beyond the hero and footer buttons, or without deck/link.txt")
check(page.count(book) == 1, "the booking link more than once")
check(page.count('<p class="cta-trial">') == 1, "the trial line under the buttons not exactly once")
# with the link the line is the only offer; without it the "7 days" button sits right above, so the line must not name the 7 days again
trial = re.search(r'<p class="cta-trial">(.*?)</p>', page)
check(bool(trial and re.search(r"\b7 (?:Tage|days)\b", trial.group(1))) == bool(link), "the trial line does not fit the buttons (7 days only with deck/link.txt)")
# no price on the deck (Paul 2026-12-21): a figure next to a currency, or "95 im Monat", in its own copy or the footer
footer = html.unescape(re.sub(r"<[^>]+>", " ", page[page.rindex("<footer"):].split("</footer>")[0]))
price = re.search(r"(?:€|\$|£|\bEUR\b|\bCHF\b|\bEuro\b)\s*\d|\d\s*(?:€|\$|£|EUR\b|CHF\b|Euro\b)"
                  r"|\d\s*(?:im|pro|per|a)\s+(?:Monat|month)\b", own_copy + " " + footer, re.I)
check(not price, f"a price on the deck: {price and price.group()!r}")
m = re.search(r'const CSV = ("(?:[^"\\]|\\.)*");', page, re.S)
check(m is not None, "embedded CSV missing")
if m:
    rows = list(csv.DictReader(io.StringIO(json.loads(m.group(1)))))
    check(len(rows) == len(cards), f"embedded CSV rows {len(rows)} != cards {len(cards)}")
    check(not re.search("phone|telefon|mobil", " ".join(rows[0] if rows else []), re.I), "a phone column in the CSV")
    check(rows == list(csv.DictReader(open("csv/output/contacts_enriched.csv", newline="", encoding="utf-8"))), "embedded CSV != csv/output file")
print("PASS" if not fails else "FAIL\n  " + "\n  ".join(fails))
sys.exit(1 if fails else 0)
