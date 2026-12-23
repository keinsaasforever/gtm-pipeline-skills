"""End-to-end check of the demo scripts on a two-card fixture: nickname greeting, the fit-length warning, per-card
contact_label, the fit box on signal cards, a published address's badge, a deck with no address, and no zero signal
count anywhere.
python3 test_references.py"""
import csv, json, os, re, subprocess, sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = {**os.environ, "PYTHONPATH": str(HERE.parent.parent / "_shared")}
tmp = Path(tempfile.mkdtemp())
for d in ("context", "csv/intermediate", "csv/output"):
    (tmp / d).mkdir(parents=True)


def run(script, *args):
    out = subprocess.run([sys.executable, str(HERE / script), *args], cwd=tmp, env=ENV, capture_output=True, text=True)
    assert script == "qa_deck.py" or out.returncode == 0, out.stderr
    return out.stdout


def write_signals(fresh):
    sig = [{"date": (datetime.utcnow() - timedelta(days=5)).strftime("%Y-%m-%d"), "summary": "Opened a cask programme.",
            "source_url": "https://acme-casks.com/news/new-cask-programme"}] if fresh else []
    with open(tmp / "csv/intermediate/signals.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["company_domain", "scoredSignals"])
        w.writeheader()
        w.writerows([{"company_domain": "acme-casks.com", "scoredSignals": json.dumps(sig)},
                     {"company_domain": "stone-spirits.com", "scoredSignals": "[]"}])


(tmp / "context/deck.json").write_text(json.dumps({
    "lang": "en", "client_name": "Acme", "client_slug": "acme", "hero_headline": "Two US cask buyers",
    "hero_intro": "Two buyers with a ready draft each.", "stat4": {"n": "1", "label": "segment"},
    "segments": [{"key": "a", "title": "Bottlers", "intro": "US bottlers."}],
    "approach_signal": "A dated development.", "approach_icp": "What each company buys.",
    "method_note": "We found no fresh signal at these companies. Every contact was checked.",
    "footer_headline": "Next?", "footer_body": "These lists, tuned closer to what you want. Fresh every week with buying signals, phone numbers and more.", "footer_meta": "Prepared for Acme",
    "cta_label": "Book a time", "signoff": {"en": "Best,\nSam"}}))
people = [("Joshua", "Lane", "acme-casks.com", "Hi Josh,", "Spirits buyer"), ("Mia", "Stone", "stone-spirits.com", "Hi Mia,", "")]


def write_contacts(mia_status="valid", mia_url="https://www.linkedin.com/in/mia"):  # "" = Mia has no address
    with open(tmp / "csv/intermediate/contacts_enriched.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["company_name", "company_domain", "segment", "full_name", "first_name", "last_name",
                                          "linkedin_profile_url", "email", "email_status", "country"])
        w.writeheader()
        for first, last, dom, _, _ in people:
            kept = first == "Mia" and mia_status
            w.writerow({"company_name": dom.split(".")[0].title(), "company_domain": dom, "segment": "a",
                        "full_name": f"{first} {last}", "first_name": first, "last_name": last,
                        "linkedin_profile_url": mia_url if first == "Mia" else f"https://www.linkedin.com/in/{first.lower()}",
                        "email": "mia@stone-spirits.com" if kept else "", "email_status": mia_status if kept else "",
                        "country": "USA"})


write_contacts()


def write_messages(greeting_for_joshua):
    msgs = {f"https://www.linkedin.com/in/{first.lower()}": {
        "job_title": "Buyer", "why_they_fit": "Bottles single casks under its own label.", "lang": "en", "register": "",
        "cta_variant": "A", "contact_label": label,
        "li_p1": f"{greeting_for_joshua if first == 'Joshua' else hi}\nYou bottle single casks under your own label.",
        "li_p2": "We source Scotch casks for US bottlers. Shall I send you three current offers?",
        **({"email_subject": "Casks", "email_p1": "Hi Mia,\nYour own label bottles single casks.",
            "email_p2": "We source Scotch casks.", "email_p3": "Shall I send three offers?\nBest,\nSam"} if first == "Mia" else
           {"email_subject": "", "email_p1": "", "email_p2": "", "email_p3": ""})}
        for first, _, _, hi, label in people}
    (tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))


write_messages("Hi Josh,")
assert "greeting" not in run("check_messages.py")          # a short form of the first name greets
write_messages("Hi Jo,")
assert "greeting 'Hi Jo,'" in run("check_messages.py")      # two letters are too short
write_messages("Hi Josh,")
assert "why_they_fit" not in run("check_messages.py")
msgs = json.loads((tmp / "csv/intermediate/messages.json").read_text())
msgs["https://www.linkedin.com/in/mia"]["why_they_fit"] = "Bottles single casks. " * 10
(tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))
assert "why_they_fit 220 > ~200" in run("check_messages.py")  # deck copy over its target: a warning
write_messages("Hi Josh,")
msgs = json.loads((tmp / "csv/intermediate/messages.json").read_text())   # the blank lines count against the caps
josh, mia = msgs["https://www.linkedin.com/in/joshua"], msgs["https://www.linkedin.com/in/mia"]
josh["li_p2"] = "A" * (399 - len(josh["li_p1"]) - 1) + "?"
mia["email_p2"] = "W" * (449 - len(mia["email_p1"].split("\n", 1)[1]) - len(mia["email_p3"].split("\n")[0]) - 2)
(tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))
out = run("check_messages.py")
assert "LinkedIn 401 > 400" in out and "email body 451 not in 320-450" in out, out
write_messages("Hi Josh,")

write_signals(fresh=True)                                  # a hook that restates its signal or names a job ad fails
msgs = json.loads((tmp / "csv/intermediate/messages.json").read_text())
msgs["https://www.linkedin.com/in/joshua"]["li_p1"] = "Hi Josh,\nAcme opened a cask programme, Josh."
msgs["https://www.linkedin.com/in/mia"]["email_p1"] = "Hi Mia,\nStone Spirits is hiring a cask buyer."
(tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))
out = run("check_messages.py")
assert "Acme-Casks: li hook restates the signal" in out and "Stone-Spirits: email hook names a job ad 'is hiring'" in out, out
write_messages("Hi Josh,")
assert "hook" not in run("check_messages.py")              # the fixture's own hooks say what it means for them

write_signals(fresh=False)
run("build_output.py")
run("render_deck.py", "deck.html")
page = (tmp / "deck.html").read_text()
assert "buying signal" not in page.split("<footer>")[0] and "0 with" not in page, "a zero signal count shows"
rows = {r["full_name"]: r for r in csv.DictReader(open(tmp / "csv/output/contacts_enriched.csv", newline="", encoding="utf-8"))}
assert rows["Mia Stone"]["email_message"] == ("Hi Mia,\nYour own label bottles single casks.\n\nWe source Scotch casks.\n\n"
                                             "Shall I send three offers?\n\nBest,\nSam"), "a blank line between the email paragraphs and before the sign-off"
assert rows["Joshua Lane"]["linkedin_message"] == ("Hi Josh,\nYou bottle single casks under your own label.\n\n"
    "We source Scotch casks for US bottlers. Shall I send you three current offers?"), "a blank line between the LinkedIn paragraphs"
assert "no fresh signal" not in page and "Every contact was checked." in page
assert '<div class="clabel">Spirits buyer</div>' in page and '<div class="clabel">Decision-maker</div>' in page
assert ">named contacts<" in page
assert run("qa_deck.py", "deck.html").startswith("PASS")
cfg = json.loads((tmp / "context/deck.json").read_text())     # no signal card: a sentence saying "no signal" is cut, never the teaser
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "footer_body": "No stale lists, fresh every week with buying signals."}))
run("render_deck.py", "deck.html")
assert "footer body is empty" in run("qa_deck.py", "deck.html")
(tmp / "context/deck.json").write_text(json.dumps(cfg))

write_signals(fresh=True)                                  # one signal renders as before
run("build_output.py")
run("render_deck.py", "deck.html")
page = (tmp / "deck.html").read_text()
assert ">1</div><div class=\"l\">with a fresh buying signal<" in page and "no fresh signal" in page
assert page.count('<div class="siglabel">Why they fit</div>') == 2   # the signal card keeps its fit box
assert run("qa_deck.py", "deck.html").startswith("PASS")

write_contacts(mia_status="published")                     # an address the organisation's own site prints: its own badge
run("build_output.py")
run("render_deck.py", "deck.html")
page = (tmp / "deck.html").read_text()
assert '<span class="est est-pub">published on their website</span>' in page and "verified" not in page
assert ">email addresses<" in page and "checked email addresses" not in page   # the tile no longer says checked
assert run("qa_deck.py", "deck.html").startswith("PASS")
(tmp / "bad.html").write_text(page.replace('est est-pub">published on their website', 'est est-ok">verified'))
assert "badge claims verified for a published address" in run("qa_deck.py", "bad.html")

imprint = "https://stone-spirits.com/impressum"            # no LinkedIn profile: keyed on the page that names her, email draft only
write_contacts(mia_url=imprint)
msgs = json.loads((tmp / "csv/intermediate/messages.json").read_text())
msgs[imprint] = {**msgs.pop("https://www.linkedin.com/in/mia"), "li_p1": "", "li_p2": ""}
(tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))
assert "LinkedIn" not in run("check_messages.py")
run("build_output.py")
run("render_deck.py", "deck.html")
page = (tmp / "deck.html").read_text()
assert f'<a href="{imprint}" target="_blank" rel="noopener">Impressum</a>' in page
assert page.count('<span class="ml">LinkedIn</span>') == 1 and page.count('<span class="ml">Subject</span>') == 1   # Joshua's and hers
assert run("qa_deck.py", "deck.html").startswith("PASS")
rows = {r["full_name"]: r for r in csv.DictReader(open(tmp / "csv/output/contacts_enriched.csv", newline="", encoding="utf-8"))}
mia = rows["Mia Stone"]
assert (mia["linkedin_url"], mia["source_url"], mia["linkedin_message"]) == ("", imprint, "") and mia["email_message"] and rows["Joshua Lane"]["source_url"] == ""
msgs[imprint]["li_p1"] = "Hi Mia,\nYour label."
(tmp / "csv/intermediate/messages.json").write_text(json.dumps(msgs))
assert "Stone-Spirits: LinkedIn draft without a LinkedIn profile" in run("check_messages.py")
write_contacts(mia_status="", mia_url=imprint)
assert "Stone-Spirits: no LinkedIn profile and no kept address" in run("check_messages.py")
write_messages("Hi Josh,")

rows = json.loads((tmp / "csv/intermediate/deck_data.json").read_text())   # an office mailbox says so; a contact called Clay is no provider
rows[1].update(email="info@stone-spirits.com", full_name="Mia Clay")
(tmp / "csv/intermediate/deck_data.json").write_text(json.dumps(rows))
run("render_deck.py", "deck.html")
assert ">office mailbox, verified</span>" in (tmp / "deck.html").read_text()
assert run("qa_deck.py", "deck.html").startswith("PASS")

write_contacts(mia_status="")                              # no card keeps an address: the deck still builds
run("build_output.py")
run("render_deck.py", "deck.html")
assert 'class="cmail"' not in (tmp / "deck.html").read_text()
assert run("qa_deck.py", "deck.html").startswith("PASS")

page = (tmp / "deck.html").read_text()                     # no link file: booking + trial start, the trial line, no hero button
assert '<a class="cta-btn" href="https://calendar.google.com/calendar/appointments/' in page and "/open/" not in page
assert '<a class="cta-btn cta-alt" href="https://sales.keinsaas.com/signup?ref=demo"' in page
assert '<p class="cta-trial">No commitment, no credit card.</p>' in page and "€" not in page   # the "7 days" button sits right above
assert ">Try it for 7 days</a>" in page and "cta-hero" not in page and "Book a time" not in page
assert ('<div class="hero-note"><p class="disclaimer">A real lead list that fits your criteria, found by the engine behind our Sales Agent.</p>' in page
        and "<title>Lead list · Acme | keinsaas</title>" in page and "Lead list · Acme × keinsaas" in page and ">Book a strategy call &#8594;</a>" in page)
assert not re.search(r"sample|demo", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", page, flags=re.S), re.I)   # no "sample", no "demo" anywhere visible
link = "https://sales.keinsaas.com/open/" + "A1b2-C3d4_" * 4 + "xyz"   # made up, the token's 43 characters
(tmp / "deck").mkdir()
(tmp / "deck/link.txt").write_text(link + "\n")
out = run("render_deck.py", "deck.html")
page = (tmp / "deck.html").read_text()
assert link not in out and page.count(link) == 2 and "/signup" not in page, "the link twice: the hero note's button and the main button"
assert f'<a class="cta-btn cta-hero" href="{link}" target="_blank" rel="noopener">Open in Sales Agent &#8594;</a>' in page
assert ('<p class="disclaimer">Your first real lead list, found by the engine behind our Sales Agent to match your criteria. '
        'It is already in your Sales Agent, drafts included.</p>') in page
assert (f'<a class="cta-btn" href="{link}" target="_blank" rel="noopener">Open the list in Sales Agent &#8594;</a>'
        '<a class="cta-btn cta-alt" href="https://calendar.google.com/calendar/appointments/') in page
assert page.count('<p class="cta-trial">Try it for 7 days, no commitment (no credit card).</p>') == 1   # with a link too
assert run("qa_deck.py", "deck.html").startswith("PASS")   # the footer teaser says "phone numbers", no call
for ask in ("In a short call we walk you through the tool.", "Wir zeigen es dir im Termin.", "Let's book a Meeting.",
            "Im Erstgespräch zeigen wir mehr.", "Per Videocall."):
    (tmp / "context/deck.json").write_text(json.dumps({**cfg, "footer_body": ask}))
    assert "footer body asks for or mentions a call" in run("qa_deck.py", "deck.html"), ask
for cheap in ({"footer_headline": "Kostenloses Erstgespräch"}, {"hero_intro": "Start free today."}):
    (tmp / "context/deck.json").write_text(json.dumps({**cfg, **cheap}))
    assert "'free' wording in the deck's own copy" in run("qa_deck.py", "deck.html"), cheap
(tmp / "context/deck.json").write_text(json.dumps(cfg))
for demo_copy in (page.replace(">Book a strategy call<", ">Book a demo<"), page.replace("<title>Lead list", "<title>Lead demo"),
                  page.replace("Your first real lead list", "Live-Demo")):  # button, tab title, hero note
    (tmp / "bad.html").write_text(demo_copy)
    assert "demo/sample wording in the deck's own copy" in run("qa_deck.py", "bad.html")
for word in ("Demoliste", "Demo-Liste", "Livedemo", "Eine Stichprobe", "A sample of 30", "Probelauf"):   # compounds too, and the words the list never gets
    (tmp / "bad.html").write_text(page.replace(">Book a strategy call<", f">{word}<"))
    assert "demo/sample wording in the deck's own copy" in run("qa_deck.py", "bad.html"), word
(tmp / "bad.html").write_text(page.replace(">Book a strategy call<", ">We demonstrate the democratic way<"))
assert run("qa_deck.py", "bad.html").startswith("PASS")        # demonstrate / democratic are other words
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "client_name": "Demo Systems"}))
run("render_deck.py", "deck.html")
assert run("qa_deck.py", "deck.html").startswith("PASS")        # the client's own name may say demo
(tmp / "context/deck.json").write_text(json.dumps(cfg))
run("render_deck.py", "deck.html")
(tmp / "bad.html").write_text(page.replace("Your first real lead list, found by the engine behind our Sales Agent to match your criteria. It is already in your Sales Agent, drafts included.", "A real lead list."))
assert "the hero note's wording does not fit deck/link.txt" in run("qa_deck.py", "bad.html")   # the with-link note needs the link
for priced in ("Try it for 7 days, then from €95 a month.", "Danach ab 95 EUR im Monat.", "Then $199 a month."):
    (tmp / "bad.html").write_text(page.replace("Try it for 7 days, no commitment (no credit card).", priced))
    assert "a price on the deck" in run("qa_deck.py", "bad.html"), priced
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "hero_intro": "Lists like these from 95 a month."}))
assert "a price on the deck" in run("qa_deck.py", "deck.html")
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "footer_meta": "Prepared for Euro-Leasing · 95 % of them"}))
run("render_deck.py", "deck.html")
assert run("qa_deck.py", "deck.html").startswith("PASS")          # a name or a share is no price
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "lang": "de"}))   # the German line, once, passes the Du-form scan
run("render_deck.py", "deck.html")
de = (tmp / "deck.html").read_text()
assert de.count('<p class="cta-trial">7 Tage unverbindlich testen (ohne Kreditkarte).</p>') == 1 and "<title>Lead-Liste · Acme | keinsaas</title>" in de
assert ('<p class="disclaimer">Deine erste echte Lead-Liste, nach deinen Kriterien gefunden von der Engine hinter unserem Sales Agent. '
        'Du findest sie schon in deinem Sales Agent, mit allen Entwürfen.</p>') in de
assert run("qa_deck.py", "deck.html").startswith("PASS")
(tmp / "bad.html").write_text(page.replace('<p class="cta-trial">Try it for 7 days, no commitment (no credit card).</p>', '<p class="cta-trial">No commitment, no credit card.</p>'))
assert "the trial line does not fit the buttons" in run("qa_deck.py", "bad.html")   # with the link the line is the only offer
(tmp / "context/deck.json").write_text(json.dumps(cfg))
run("render_deck.py", "deck.html")
for once in (page.replace('<p class="cta-trial">', '<p>'), page.replace("</footer>", '<p class="cta-trial">x</p></footer>')):
    (tmp / "bad.html").write_text(once)
    assert "the trial line under the buttons not exactly once" in run("qa_deck.py", "bad.html")
(tmp / "bad.html").write_text(page.replace("</footer>", f'<p>{link.removeprefix("https://")}</p></footer>'))
assert "a workspace link beyond the hero and footer buttons" in run("qa_deck.py", "bad.html")   # also as bare text
(tmp / "bad.html").write_text(page.replace(f'<a class="cta-btn cta-hero" href="{link}"', '<a class="cta-btn cta-hero" href="https://keinsaas.com/"'))
assert "the hero note's button is not" in run("qa_deck.py", "bad.html")
(tmp / "bad.html").write_text(page.replace("</footer>", "<p>Tel. 030 1234567</p></footer>"))   # a made-up number
assert "phone number on the deck" in run("qa_deck.py", "bad.html")
swapped = page.replace(f'class="cta-btn" href="{link}"', f'class="cta-btn cta-alt" href="{link}"')  # the link outlined
(tmp / "bad.html").write_text(swapped.replace('class="cta-btn cta-alt" href="https://calendar', 'class="cta-btn" href="https://calendar'))
assert "the main button is not" in run("qa_deck.py", "bad.html")
(tmp / "deck/link.txt").write_text(link[:-1])               # a short token: render and QA both refuse
bad = subprocess.run([sys.executable, str(HERE / "render_deck.py"), "deck.html"], cwd=tmp, env=ENV, capture_output=True, text=True)
assert bad.returncode == 1 and "holds no" in bad.stderr and link[:-1] not in bad.stderr + bad.stdout
(tmp / "deck/link.txt").unlink()                           # a deck rendered with a link fails QA without the file
out = run("qa_deck.py", "deck.html")
assert "without deck/link.txt" in out and "not exactly once" not in out
(tmp / "context/deck.json").write_text(json.dumps({**cfg, "lang": "de"}))   # German without the link: the short line, the list-only note
run("render_deck.py", "deck.html")
de = (tmp / "deck.html").read_text()
assert '<p class="cta-trial">Unverbindlich und ohne Kreditkarte.</p>' in de and ">Jetzt 7 Tage testen</a>" in de and "cta-hero" not in de
assert '<p class="disclaimer">Eine echte Lead-Liste nach deinen Kriterien, gefunden von der Engine hinter unserem Sales Agent.</p>' in de
assert run("qa_deck.py", "deck.html").startswith("PASS")
(tmp / "bad.html").write_text(de.replace("Unverbindlich und ohne Kreditkarte.", "7 Tage unverbindlich testen (ohne Kreditkarte)."))
assert "the trial line does not fit the buttons" in run("qa_deck.py", "bad.html")   # the button above already says the 7 days
(tmp / "context/deck.json").write_text(json.dumps(cfg))
run("render_deck.py", "deck.html")
preview = "https://preview.example.test/open/" + "A1b2-C3d4_" * 4 + "xyz"   # a test on a preview's origin
(tmp / "deck/link.txt").write_text(preview)
bad = subprocess.run([sys.executable, str(HERE / "render_deck.py"), "deck.html"], cwd=tmp, env=ENV, capture_output=True, text=True)
assert bad.returncode == 1 and "holds no https://sales.keinsaas.com/open/" in bad.stderr   # the live origin by default
ENV["SALES_AGENT_ORIGIN"] = "https://preview.example.test"
run("render_deck.py", "deck.html")
assert f'<a class="cta-btn" href="{preview}"' in (tmp / "deck.html").read_text()
assert run("qa_deck.py", "deck.html").startswith("PASS")
print("ok")
