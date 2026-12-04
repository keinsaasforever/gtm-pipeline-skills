"""The domain check honours the company's mail domains. python3 test_email_domain.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from email_domain import email_domain_matches as m

# The domain check: the website domain, plus the mail domains the company's own evidence ties to it (a supplier
# run, 2026-10-12: site on one domain, imprint info@ on another that redirects to the site).
assert m("rc@site-alu.de", "site-alu.de") == "match"
assert m("rc@group-mail.de", "site-alu.de") == "mismatch"                      # the website alone drops it
assert m("rc@group-mail.de", "site-alu.de", "group-mail.de") == "match"        # the imprint's domain keeps it
assert m("rc@site-alu.de", "site-alu.de", "group-mail.de") == "match"          # the website still counts
assert m("rc@mx.group-mail.de", "https://www.site-alu.de/", "other.com group-mail.de") == "subdomain"
assert m("rc@group-mail.com", "site-alu.de", "group-mail.de") == "other_tld"   # dropped like a mismatch
assert m("rc@stranger.de", "site-alu.de", "group-mail.de") == "mismatch"
assert m("", "site-alu.de") == "" and m("rc@x.de", "", "") == ""
print("ok")
