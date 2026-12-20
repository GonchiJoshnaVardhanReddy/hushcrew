"""Disposable keyword indexes inside the private, encrypted workspace.

Only the latest eligible set for each appointment is cached. Neither access
decisions nor search results are reusable. Positions refer to the caller's
freshly filtered list and never identify a note by themselves.
"""
from hashlib import sha256
from math import sqrt
from unicodedata import unidata_version

from pydantic_core import to_json

from hushcrew.agents import intelligence

KEY = "noteIndexes"
BATCH = 64
MIN_ROWS = 8
MAX_ROWS = 512
MAX_BYTES = 64 * 1024
# Bump the format number if tokenization or the posting layout changes.
FORMAT = sha256(to_json([1, unidata_version, intelligence.ALIASES, sorted(intelligence.STOP)])).hexdigest()


def discard(state, agent_id=None):
    private = state["private"]
    entries = private.get(KEY)
    if agent_id is not None and isinstance(entries, dict):
        entries.pop(agent_id, None)
        if entries:
            return
    private.pop(KEY, None)


def prune(state, today):
    """Drop retired appointments and expired postings at the next checkpoint."""
    entries = state["private"].get(KEY)
    if entries is None:
        return
    if not isinstance(entries, dict):
        discard(state)
        return
    active = {a["id"] for a in state["agents"] if a["active"]}
    for key, entry in list(entries.items()):
        expiry = entry.get("expires") if isinstance(entry, dict) else None
        if key not in active or not isinstance(expiry, str) or (expiry and expiry <= today):
            discard(state, key)


def native_available():
    return hasattr(intelligence._lexicon, "indexed_scores")


def _build(texts):
    blocks = []
    for offset in range(0, len(texts), BATCH):
        rows = texts[offset:offset + BATCH]
        if native_available() and all(t.isascii() for t in rows):
            widths, terms = intelligence._lexicon.index(rows)
        else:
            widths, terms = [], {}
            for position, text in enumerate(rows):
                words = intelligence.vector(text)
                widths.append(len(words))
                for word in words:
                    terms[word] = terms.get(word, 0) | (1 << position)
        blocks.append([widths, terms])
    return blocks


def _lookup(query, blocks):
    native = native_available() and query.isascii() and len(query) <= 32768
    words = None if native else intelligence.vector(query)
    for widths, terms in blocks:
        if native:
            yield from intelligence._lexicon.indexed_scores(query, widths, terms)
            continue
        counts = [0] * len(widths)
        for word in words:
            mask = terms.get(word, 0)
            if not 0 <= mask < (1 << len(widths)):
                raise ValueError("Invalid posting")
            while mask:
                bit = mask & -mask
                counts[bit.bit_length() - 1] += 1
                mask ^= bit
        for count, width in zip(counts, widths, strict=True):
            yield count, count / sqrt(len(words) * width) if count else 0.0


def match(state, agent_id, query, eligible):
    """Validate source order and cache contents before using any posting."""
    texts = [n["text"] for n in eligible]
    if not MIN_ROWS <= len(texts) <= MAX_ROWS or any(len(t) > 600 for t in texts):
        discard(state, agent_id)
        return intelligence.lexical_scores(query, texts)
    private = state["private"]
    if not isinstance(private.get(KEY), dict):
        private[KEY] = {}
    entries = private[KEY]
    entry = entries.get(agent_id)
    expiry = min((n["expires"] for n in eligible if n.get("expires")), default="")
    ids = [n["id"] for n in eligible]
    source = sha256(to_json([FORMAT, state["boundary"]["workspace"], agent_id, expiry, ids, texts])).digest()
    if isinstance(entry, dict) and entry.get("expires") == expiry:
        blocks = entry.get("blocks")
        if isinstance(blocks, list) and entry.get("digest") == sha256(source + to_json(blocks)).hexdigest():
            return _lookup(query, blocks)
    blocks = _build(texts)
    encoded = to_json(blocks)
    if len(encoded) <= MAX_BYTES:
        entries[agent_id] = dict(blocks=blocks, expires=expiry, digest=sha256(source + encoded).hexdigest())
    else:
        discard(state, agent_id)
    return _lookup(query, blocks)
