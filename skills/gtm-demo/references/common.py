"""Shared loaders for the demo reference scripts. Run every script from {client-slug}-gtm/."""
import csv, json, os, re, sys

sys.path.insert(0, os.path.expanduser("~/.claude/skills/gtm-pipeline/_shared"))
KEPT = ("valid", "valid-risky", "published")  # statuses that ship (gtm-demo Step 5)
ORIGIN = os.environ.get("SALES_AGENT_ORIGIN", "https://sales.keinsaas.com")  # another origin only to test on a preview
DEMO_LINK = re.compile(re.escape(ORIGIN) + r"/open/[A-Za-z0-9_-]{43}")  # a personal workspace link


def deck_config():
    return json.load(open("context/deck.json", encoding="utf-8"))


def demo_link():
    """The requester's own Sales Agent workspace link from deck/link.txt, or "" without the file. Never print it."""
    if not os.path.exists("deck/link.txt"):
        return ""
    link = open("deck/link.txt", encoding="utf-8").read().strip()
    if not DEMO_LINK.fullmatch(link):
        sys.exit(f"deck/link.txt holds no {ORIGIN}/open/<token> link")
    return link


def contacts():
    return list(csv.DictReader(open("csv/intermediate/contacts_enriched.csv", encoding="utf-8")))


def messages():
    return json.load(open("csv/intermediate/messages.json", encoding="utf-8"))


def signals():
    """{company_domain: first kept signal or None} from signal-search's signals.csv."""
    out = {}
    for r in csv.DictReader(open("csv/intermediate/signals.csv", encoding="utf-8")):
        kept = json.loads(r.get("scoredSignals") or "[]")
        out[r["company_domain"]] = kept[0] if kept else None
    return out


def is_li(url):
    """A LinkedIn profile. A contact without one is keyed on the page that names them (imprint, contact page, article)."""
    return "linkedin.com/in/" in (url or "")


def has_address(c):
    return bool((c.get("email") or "").strip()) and c.get("email_status") in KEPT
