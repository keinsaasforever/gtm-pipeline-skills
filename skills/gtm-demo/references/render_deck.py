"""Render the keinsaas lead-list deck from ../deck_template.html + context/deck.json + csv/intermediate/deck_data.json
+ csv/output/contacts_enriched.csv (embedded for the download button). python3 render_deck.py <out.html>"""
import html, json, os, re, sys
from common import deck_config, demo_link, is_li

TPL = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deck_template.html"), encoding="utf-8").read()
cfg, data = deck_config(), json.load(open("csv/intermediate/deck_data.json", encoding="utf-8"))
csv_text = open("csv/output/contacts_enriched.csv", encoding="utf-8", newline="").read()
LABELS = {
    "de": dict(signal="Kaufsignal", fit="Warum es passt", contact="Entscheider", subject="Betreff", draft="Nachrichtenentwurf",
               verified="verifiziert", likely="wahrscheinlich gültig", published="auf der Website veröffentlicht", on_request="E-Mail auf Anfrage", office="Büropostfach", source="Quelle",
               cta_a="CTA A · Frage", cta_b="CTA B · Angebot", sig_first="Signal zuerst", icp="ICP-Fit", segment="Segment",
               meta=("{n} {org}", "{s} mit aktuellem Kaufsignal", "{m} mit E-Mail"), tag_sig="Signal",
               stat1="Entscheider", stat1_named="Ansprechpartner", stat2="mit aktuellem Kaufsignal", stat3="geprüfte E-Mail-Adressen", stat3_all="E-Mail-Adressen",
               eyebrow="Lead-Liste", disclaimer="Eine echte Lead-Liste nach deinen Kriterien, gefunden von der Engine hinter unserem Sales Agent.",
               disclaimer_link="Deine erste echte Lead-Liste, nach deinen Kriterien gefunden von der Engine hinter unserem Sales Agent. Du findest sie schon in deinem Sales Agent, mit allen Entwürfen.",
               download="CSV herunterladen", expand="Alle aufklappen", collapse="Alle zuklappen", signup="Jetzt 7 Tage testen",
               open_list="Liste im Sales Agent öffnen", hero_open="Im Sales Agent öffnen", book="Strategie-Call buchen",
               trial="7 Tage unverbindlich testen (ohne Kreditkarte).",  # no price on the deck (Paul 2026-12-21)
               trial_btn="Unverbindlich und ohne Kreditkarte.",  # without the link "Jetzt 7 Tage testen" sits right above: no second offer
               card_open="Ansprechpartner", card_close="Zuklappen",
               months=["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]),
    "en": dict(signal="Buying signal", fit="Why they fit", contact="Decision-maker", subject="Subject", draft="Draft message",
               verified="verified", likely="likely valid", published="published on their website", on_request="Email on request", office="office mailbox", source="Source",
               cta_a="CTA A · Question", cta_b="CTA B · Offer", sig_first="Signal first", icp="ICP fit", segment="Segment",
               meta=("{n} {org}", "{s} with a fresh buying signal", "{m} with email"), tag_sig="Signal",
               stat1="decision-makers", stat1_named="named contacts", stat2="with a fresh buying signal", stat3="checked email addresses", stat3_all="email addresses",
               eyebrow="Lead list", disclaimer="A real lead list that fits your criteria, found by the engine behind our Sales Agent.",
               disclaimer_link="Your first real lead list, found by the engine behind our Sales Agent to match your criteria. It is already in your Sales Agent, drafts included.",
               download="Download CSV", expand="Expand all", collapse="Collapse all", signup="Try it for 7 days",
               open_list="Open the list in Sales Agent", hero_open="Open in Sales Agent", book="Book a strategy call",
               trial="Try it for 7 days, no commitment (no credit card).", trial_btn="No commitment, no credit card.",
               card_open="Contact", card_close="Close",
               months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]),
}
L = LABELS[cfg["lang"]]
ORG = cfg.get("org_plural") or ("Unternehmen" if cfg["lang"] == "de" else "companies")  # e.g. "charities", "Kommunen"
BADGE = {"valid": ("est-ok", L["verified"]), "valid-risky": ("est-ok", L["likely"]), "published": ("est-pub", L["published"])}
OFFICE = re.compile(r"^(info|kontakt|contact|office|mail|post|service|buero|team|zentrale|anfrage|geschaeftsleitung)@", re.I)  # not the person's own
e = lambda s: html.escape(str(s or ""), quote=True)
para = lambda s: e(s).replace("\n", "<br>")


def fmt_date(d):
    if len(d) == 7:  # YYYY-MM: month-level date (a job change's start month)
        y, m = map(int, d.split("-"))
        return f"{L['months'][m - 1]} {y}"
    y, m, dd = map(int, d[:10].split("-"))
    return f"{dd}. {L['months'][m - 1]} {y}" if cfg["lang"] == "de" else f"{L['months'][m - 1]} {dd}, {y}"


def card(r):
    sig = r["group"] == "signal"
    tag = f'<span class="tag tag-sig">{L["tag_sig"]}</span>' if sig else f'<span class="tag tag-icp">{L["icp"]}</span>'
    # every card says why the contact fits; a signal card shows its signal above that
    box = f'<div class="signal sig-fit"><div class="siglabel">{L["fit"]}</div><div class="sigtext">{e(r["why_they_fit"])}</div></div>'
    if sig:
        box = (f'<div class="signal sig-hot"><div class="siglabel">{L["signal"]}</div><div class="sigtext">{e(r["signal_text"])}</div>'
               f'<a class="sigsrc" href="{e(r["signal_source_url"])}" target="_blank" rel="noopener">&#8599; {e(r["signal_source_label"])} · {fmt_date(r["signal_date"])}</a></div>') + box
    if r["email"]:
        cls, label = BADGE[r["email_status"]]  # KeyError = a build bug: an unchecked address reached the deck
        if OFFICE.match(r["email"]):
            label = f'{L["office"]}, {label}'
        mail = f'<span class="cmail">{e(r["email"])}</span> <span class="est {cls}">{label}</span>'
    else:
        mail = f'<span class="est est-warn">{L["on_request"]}</span>'
    li, url = is_li(r["linkedin_url"]), r["linkedin_url"]
    who = "LinkedIn" if li else "Impressum" if "impressum" in url.lower() else L["source"]
    contact = (f'<div class="contact"><div class="clabel">{e(r.get("contact_label") or L["contact"])}</div><div class="cname"><strong>{e(r["full_name"])}</strong>'
               f'<span class="ctitle"> · {e(r["job_title"])}</span></div><div class="clinks"><a href="{e(url)}" target="_blank" rel="noopener">{who}</a> · {mail}</div></div>')
    email_block = ""
    if r["email"]:
        email_block = (f'<div class="msg-sub"><span class="ml">{L["subject"]}</span> {e(r["email_subject"])}</div><div class="msg-body">'
                       + "".join(f'<p class="mp">{para(r[k])}</p>' for k in ("email_p1", "email_p2", "email_p3") if r.get(k)) + "</div>")
    li_cls = "msg-sub li" if email_block else "msg-sub"
    li_block = (f'<div class="{li_cls}"><span class="ml">LinkedIn</span></div><div class="msg-body">'
                + "".join(f'<p class="mp">{para(r[k])}</p>' for k in ("li_p1", "li_p2") if r.get(k)) + "</div>") if li else ""
    cta = L["cta_a"] if r["cta_variant"] == "A" else L["cta_b"]
    return (f'<details class="lead"><summary class="lead-top"><img class="fav" src="https://www.google.com/s2/favicons?domain={e(r["company_domain"])}&sz=64" alt="" loading="lazy" onerror="this.style.display=\'none\'">'
            f'<div class="lead-id"><div class="lead-name">{e(r["company_name"])}</div><a class="lead-domain" href="https://{e(r["company_domain"])}" target="_blank" rel="noopener">{e(r["company_domain"])}</a></div>'
            f'<div class="lead-tags">{tag}<span class="tag">{e(r["location"])}</span><span class="tag tag-lang">{e(r["lang"])}</span></div><span class="chev"><span class="chev-open">{e(L["card_open"])}</span><span class="chev-close">{e(L["card_close"])}</span><span class="chev-arrow" aria-hidden="true">&#9662;</span></span></summary>'
            f'<div class="lead-body">{box}{contact}<div class="msg"><div class="msglabel">{L["draft"]} <span class="cta-chip">{cta}</span></div>{email_block}{li_block}</div></div></details>')


sections = []
for n, seg in enumerate([s for s in cfg["segments"] if any(r["segment"] == s["key"] for r in data)], 1):
    rows = [r for r in data if r["segment"] == seg["key"]]
    sig = sorted([r for r in rows if r["group"] == "signal"], key=lambda r: r["signal_date"], reverse=True)
    icp = [r for r in rows if r["group"] != "signal"]
    meta = " · ".join(t.format(org=ORG, n=len({r["company_domain"] for r in rows}), s=len(sig), m=sum(bool(r["email"]) for r in rows))
                      for t in L["meta"] if sig or "{s}" not in t)  # a zero signal count never shows
    body = [f'<section class="seg"><div class="seg-head"><div class="seg-kicker">{L["segment"]} {n}</div><h2>{e(seg["title"])}</h2><p>{e(seg["intro"])}</p><div class="seg-meta">{meta}</div></div>']
    if sig:
        body.append(f'<div class="approach sig"><h3>{L["sig_first"]}</h3><p>{e(cfg["approach_signal"])}</p></div>')
        body += [card(r) for r in sig]
    if icp:
        body.append(f'<div class="approach icp"><h3>{L["icp"]}</h3><p>{e(cfg["approach_icp"])}</p></div>')
        body += [card(r) for r in icp]
    body.append("</section>")
    sections.append("\n".join(body))

start = TPL.index("  <!-- ============================================================\n       SEGMENT")
end = TPL.index('  <p class="note">')
page = TPL[:start] + "\n".join(sections) + "\n\n" + TPL[end:]
n_sig = sum(r["group"] == "signal" for r in data)
if not n_sig:  # zero signals never show (Paul, 2026-10-09): no signal tile, no "0 … signal" sentence in the copy
    page = re.sub(r"\n[^\n]*\{\{STAT2_N\}\}[^\n]*", "", page)
    zero = re.compile(r"[^.!?]*\b(?:0|zero|null|no|none|kein\w*)\b[^.!?]*signal[^.!?]*[.!?]?\s*", re.I)
    for k in ("hero_headline", "hero_intro", "method_note", "footer_headline", "footer_body", "footer_meta"):
        cfg[k] = zero.sub("", cfg[k]).strip()
book = ("https://calendar.google.com/calendar/appointments/schedules/AcZssZ3GtDafshGBFMT8j6ThW0mQ3wjSpKod2bJpu0KqktYZ7Mr-tcPQdHZ6bmN7EyIxqQ2Ln-AwLtZX", L["book"])  # fixed, never "Demo": an old deck.json's cta_label is ignored
# The 7-day trial start in the Sales Agent. ref=demo counts it. No "free"/"gratis" in the labels (Paul 2026-12-18).
start = ("https://sales.keinsaas.com/signup?ref=demo", L["signup"])
link = demo_link()  # the requester's own workspace is the main button, the booking the second (Paul 2026-12-12)
(main_url, main_label), (alt_url, alt_label) = ((link, L["open_list"]), book) if link else (book, start)
if not link:  # the hero note's button opens the workspace too, so it exists only with one
    page = re.sub(r"\n[^\n]*\{\{LBL_HERO_OPEN\}\}[^\n]*", "", page)
tokens = {
    "LANG": cfg["lang"], "CLIENT_NAME": cfg["client_name"], "HERO_HEADLINE": cfg["hero_headline"], "HERO_INTRO": cfg["hero_intro"],
    "STAT1_N": str(len(data)), "STAT1_LABEL": L["stat1_named"] if any(r.get("contact_label") for r in data) else L["stat1"],
    "STAT2_N": str(n_sig), "STAT2_LABEL": L["stat2"],
    # a published address was never checked: with one in the deck the tile stops saying "checked"
    "STAT3_N": str(sum(bool(r["email"]) for r in data)),
    "STAT3_LABEL": L["stat3_all"] if any(r["email_status"] == "published" for r in data) else L["stat3"],
    "STAT4_N": cfg["stat4"]["n"], "STAT4_LABEL": cfg["stat4"]["label"],
    "LBL_EYEBROW": L["eyebrow"], "LBL_DISCLAIMER": L["disclaimer_link" if link else "disclaimer"], "LBL_DOWNLOAD": L["download"], "LBL_EXPAND": L["expand"], "LBL_COLLAPSE": L["collapse"], "LBL_CARD_OPEN": L["card_open"], "LBL_CARD_CLOSE": L["card_close"], "LBL_HERO_OPEN": L["hero_open"],
    "METHOD_NOTE": cfg["method_note"], "FOOTER_HEADLINE": cfg["footer_headline"], "FOOTER_BODY": cfg["footer_body"],
    "FOOTER_META": cfg["footer_meta"], "CSV_FILENAME": f'{cfg["client_slug"]}_prospects.csv',
    "MAIN_URL": main_url, "MAIN_LABEL": main_label, "ALT_URL": alt_url, "ALT_LABEL": alt_label,
    "TRIAL": L["trial" if link else "trial_btn"],
}
page = re.sub(r"<!--.*?-->\n?", "", page, flags=re.S)  # template authoring notes stay out of the deliverable
page = page.replace('"{{CSV_DATA}}"', json.dumps(csv_text, ensure_ascii=False).replace("</", "<\\/"))
for k, v in tokens.items():
    page = page.replace("{{" + k + "}}", e(v))
open(sys.argv[1], "w", encoding="utf-8").write(page)
print(f"wrote {sys.argv[1]}: {len(data)} cards; unfilled tokens: {sorted(set(re.findall(r'{{[A-Z0-9_]+}}', page)))}")
