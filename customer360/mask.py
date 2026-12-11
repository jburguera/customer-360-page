"""Masking of contact data. The page only ever receives the masked values (SPEC 7.1)."""

DOT = "•"


def mask_email(email):
    """a•••@mail.example: first letter, three dots and the domain."""
    if not email or "@" not in email:
        return ""
    local, domain = email.rsplit("@", 1)
    return f"{local[:1]}{DOT * 3}@{domain}"


def mask_phone(phone):
    """••• ••• 123: only the last three digits."""
    if not phone:
        return ""
    return f"{DOT * 3} {DOT * 3} {phone[-3:]}"


def mask_tax_id(tax_id):
    """•••••937M: only the last four characters."""
    if not tax_id:
        return ""
    return f"{DOT * 5}{tax_id[-4:]}"


def email_key(email):
    """Short fingerprint of a lowercased email (32-bit FNV-1a, 8 hex characters).

    The page keeps this instead of the email, so someone who types a full email in the
    search box finds the person without the page carrying the email itself. The page
    script computes the same fingerprint for what is typed.
    """
    h = 0x811C9DC5
    for byte in (email or "").strip().lower().encode("utf-8"):
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"
