"""Resolve a Riftbound (Piltover Archive) decklist into card codes + quantities.

Two input shapes are accepted by :func:`resolve`:

* A Piltover Archive deck URL (``https://piltoverarchive.com/decks/view/<uuid>``),
  which is scraped for card images.
* A pasted/text decklist, one card per line: ``<qty> <CODE> [rotate]``. Blank lines
  and ``#`` comments are ignored. A card name after the code is allowed and captured
  for nicer print filenames, so the site's "Export" output (e.g. ``3 Defy (OGN-045)``)
  works too.

Each card resolves to ``{"qty": int, "rotate": bool, "name": str | None}``. Battlefields
are landscape on the CDN and carry ``rotate=90`` in their image params; ``rotate`` marks
them so the print pipeline can rotate them into the portrait slot.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from urllib.request import Request, urlopen

CODE_RE = re.compile(r"^[A-Z0-9]+-[0-9]+[a-zA-Z]?\*?$")
# A card code appearing anywhere in a line (e.g. "OGN-045", "OGN-280a", "OGN-045*").
CODE_IN_LINE_RE = re.compile(r"[A-Za-z0-9]+-[0-9]+[a-zA-Z]?\*?")
# Split a code into set prefix, number, optional variant letter, optional star.
CODE_PARTS_RE = re.compile(r"^([A-Za-z0-9]+-[0-9]+)([a-zA-Z]?)(\*?)$")
USER_AGENT = "Mozilla/5.0 (riftbound-proxies)"


def normalize_code(code: str) -> str:
    """Canonicalise a card code: uppercase set/number, lowercase variant letter.

    The Piltover Archive CDN is case-sensitive on the trailing variant letter and
    serves it lowercase (``UNL-079a``, not ``UNL-079A``), so we must not uppercase
    the whole code. The set prefix is uppercased to keep cache keys consistent.
    """
    m = CODE_PARTS_RE.match(code.strip())
    if not m:
        return code.strip().upper()
    prefix, letter, star = m.groups()
    return prefix.upper() + letter.lower() + star


def _clean_name(text: str) -> str | None:
    """Reduce leftover line text (code + 'rotate' removed) to a human card name.

    Drops any parenthesised bits (the code is often wrapped, e.g. ``(OGN-045)``)
    and the ``rotate`` keyword. Returns None when nothing usable remains.
    """
    text = re.sub(r"\(([^)]*)\)", " ", text)
    text = re.sub(r"\brotate\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"[()]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" \t-")
    return text or None


def parse_decklist(text: str) -> "OrderedDict[str, dict]":
    """Parse an explicit text decklist -> OrderedDict[code] = {qty, rotate, name}.

    Accepts ``<qty> <CODE> [name] [rotate]`` and the site's export form
    ``<qty> <name> (<CODE>)`` — the card code is located anywhere in the line.
    """
    cards: "OrderedDict[str, dict]" = OrderedDict()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^(\d+)\s+(.*)$", line)
        if not m:
            continue
        rest = m.group(2)
        code_match = CODE_IN_LINE_RE.search(rest)
        if not code_match:
            continue
        qty = int(m.group(1))
        code = normalize_code(code_match.group(0))
        rotate = "rotate" in rest.lower()
        name = _clean_name(rest.replace(code_match.group(0), " ", 1))
        entry = cards.get(code)
        if entry:
            entry["qty"] += qty
            entry["rotate"] = entry["rotate"] or rotate
            entry["name"] = entry["name"] or name
        else:
            cards[code] = {"qty": qty, "rotate": rotate, "name": name}
    return cards


# A variant definition inside the deck's embedded JSON: its id maps to the printed
# card code (variantNumber).
VARIANT_DEF_RE = re.compile(
    r'"id":"([0-9a-f-]+)","cardId":"[0-9a-f-]+","setId":"[^"]*","variantNumber":"([A-Za-z0-9\-]+)"'
)
# A deck-card entry: which variant, how many copies, and the card name/type.
DECK_ENTRY_RE = re.compile(
    r'"variantId":"([0-9a-f-]+)","quantity":(\d+),'
    r'"card":\{"id":"[0-9a-f-]+","name":"([^"]*)","type":"([^"]*)"'
)


def parse_deck_url(url: str) -> "OrderedDict[str, dict]":
    """Scrape a public deck page -> OrderedDict[code] = {qty, rotate, name}.

    Piltover Archive renders the deck as a Next.js app whose React Server Component
    payload embeds the deck as JSON. We read the real per-card quantities from that
    payload (not by counting image tags, which appear many times per card via
    ``srcset``). Each deck entry references a variant id whose ``variantNumber`` is
    the printed card code; Battlefields are landscape and flagged for rotation.
    """
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=30) as resp:
        page = resp.read().decode("utf-8", errors="replace")

    # The JSON is embedded as a JS string literal, so quotes are backslash-escaped.
    text = page.replace('\\"', '"')

    variant_code = {vid: number for vid, number in VARIANT_DEF_RE.findall(text)}

    cards: "OrderedDict[str, dict]" = OrderedDict()
    for variant_id, qty, name, card_type in DECK_ENTRY_RE.findall(text):
        code = variant_code.get(variant_id)
        if not code:
            continue
        code = normalize_code(code)
        rotate = card_type.strip().lower() == "battlefield"
        entry = cards.get(code)
        if entry:
            entry["qty"] += int(qty)
            entry["rotate"] = entry["rotate"] or rotate
            entry["name"] = entry["name"] or (name or None)
        else:
            cards[code] = {"qty": int(qty), "rotate": rotate, "name": name or None}

    if not cards:
        raise ValueError(
            "Could not read any cards from that deck page. "
            "Is the URL a piltoverarchive.com/decks/view/<uuid> link?"
        )
    return cards


def _looks_like_url(source: str) -> bool:
    return bool(re.match(r"^\s*https?://", source))


def resolve(source: str) -> "OrderedDict[str, dict]":
    """Resolve either a deck URL or a pasted decklist into card entries."""
    source = source.strip()
    if not source:
        return OrderedDict()
    if _looks_like_url(source):
        return parse_deck_url(source)
    return parse_decklist(source)
