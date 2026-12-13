"""Name, address, and scanline normalization helpers for donor matching."""
import re
from difflib import SequenceMatcher

HONORIFICS = {"mr", "mrs", "ms", "miss", "dr", "rev", "pastor", "prof"}
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
ORG_SUFFIXES = {"inc", "llc", "corp", "co", "ltd", "foundation", "church", "ministries", "ministry"}

STREET_ABBR = {
    "st": "street",
    "str": "street",
    "ave": "avenue",
    "av": "avenue",
    "rd": "road",
    "dr": "drive",
    "ln": "lane",
    "blvd": "boulevard",
    "ct": "court",
    "pl": "place",
    "cir": "circle",
    "pkwy": "parkway",
    "hwy": "highway",
    "trl": "trail",
    "way": "way",
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "ne": "northeast",
    "nw": "northwest",
    "se": "southeast",
    "sw": "southwest",
    "apt": "apartment",
    "ste": "suite",
}


def clean_tokens(text):
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return cleaned.split()


def normalize_name(name):
    tokens = clean_tokens(name)
    out = []
    for tok in tokens:
        if tok in HONORIFICS or tok in SUFFIXES or tok == "and":
            continue
        if len(tok) == 1:
            # Drop single-letter middle initials when full names are compared
            continue
        out.append(tok)
    return " ".join(out)


def normalize_org_name(name):
    tokens = [t for t in clean_tokens(name) if t not in ORG_SUFFIXES and t != "the"]
    return " ".join(tokens)


def normalize_address(address1, postal=""):
    tokens = clean_tokens(address1)
    expanded = [STREET_ABBR.get(t, t) for t in tokens]
    zip5 = re.sub(r"\D", "", postal or "")[:5]
    return " ".join(expanded), zip5


def parse_scanline(scanline):
    """Parse '<7-digit-id>|<appeal>' -> (int|None, str|None)."""
    if not scanline or "|" not in scanline:
        return None, None
    raw_id, appeal = scanline.split("|", 1)
    raw_id = raw_id.strip()
    appeal = appeal.strip() or None
    if not raw_id.isdigit():
        return None, appeal
    cid = int(raw_id)
    return (cid if cid > 0 else None), appeal


def similarity(a, b):
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()