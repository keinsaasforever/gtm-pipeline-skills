"""Domain-identity cross-check: does an email's domain belong to the target company?
python3 test_email_domain.py"""
import re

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
    DIFFERENT legal entity in another country (measured 2026-09-17: a finder returned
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
