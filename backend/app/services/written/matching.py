"""Deterministic text matching for resolution points, requirements and rules.

Pattern syntax (all methods): one pattern per line; within a line, `|` separates alternatives.
Words are compared after light stemming ("restored" ~ "restore" ~ "restoring"); a trailing `*`
matches any word starting with that prefix ("compatib*"). any_of/keyword/all_of allow up to
MAX_GAP extra words between pattern words, so "restore PHP 8.1" also matches
"restore your PHP version to 8.1".
"""
import re
from dataclasses import dataclass

MAX_GAP = 2
MAX_TEXT = 20000
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._\-/][a-z0-9]+)*\*?")
_SUFFIXES = ("ing", "ed", "es", "s", "ly")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


@dataclass
class Match:
    passed: object  # True / False / None (needs manual review)
    evidence: str = ""


def normalize(text):
    return " ".join((text or "")[:MAX_TEXT].translate(_QUOTES).lower().split())


def stem(tok):
    if tok.endswith("*"):
        return tok
    if any(ch.isdigit() for ch in tok):
        return tok
    for suf in _SUFFIXES:
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            tok = tok[: -len(suf)]
            break
    if tok.endswith("e") and len(tok) > 3:
        tok = tok[:-1]
    return tok


def tokens(text):
    raw = _TOKEN_RE.findall(normalize(text))
    # Also split dotted/hyphenated tokens so "php-fpm" matches "php fpm"; keep the joined form first.
    out = []
    for t in raw:
        out.append(stem(t.rstrip("*")))
    return out


_SEP = "./_-"


def _tok_eq(pat, tok):
    if pat.endswith("*"):
        return tok.startswith(pat[:-1])
    if pat == tok:
        return True
    # A pattern may match one component of a compound token: "admin-ajax" in "/wp-admin/admin-ajax.php".
    if any(c in tok for c in _SEP) and len(pat) >= 3:
        i = tok.find(pat)
        while i != -1:
            end = i + len(pat)
            if (i == 0 or tok[i - 1] in _SEP) and (end == len(tok) or tok[end] in _SEP):
                return True
            i = tok.find(pat, i + 1)
    return False


def find_sequence(pattern, toks, gap=MAX_GAP):
    """Return (start, end) of the first occurrence of pattern tokens in order with <= gap words between."""
    pat = [stem(t) if not t.endswith("*") else t for t in _TOKEN_RE.findall(normalize(pattern))]
    if not pat:
        return None
    for start, tok in enumerate(toks):
        if not _tok_eq(pat[0], tok):
            continue
        pos, ok = start, True
        for p in pat[1:]:
            nxt = next((k for k in range(pos + 1, min(len(toks), pos + gap + 2)) if _tok_eq(p, toks[k])), None)
            if nxt is None:
                ok = False
                break
            pos = nxt
        if ok:
            return start, pos
    return None


def _line_matches(line, toks, gap):
    for alt in line.split("|"):
        hit = find_sequence(alt, toks, gap)
        if hit:
            return alt.strip()
    return None


def _lines(value):
    return [ln.strip() for ln in (value or "").split("\n") if ln.strip()]


def match(method, value, text, language_check=None):
    """Evaluate one item against the response text."""
    lines = _lines(value)
    if method == "manual":
        return Match(None, "Manual review required")
    if method == "language":
        if language_check is None:
            return Match(None, "Language checks unavailable")
        results = [language_check(name) for name in lines]
        if any(r is None for r in results):
            return Match(None, "Language check unavailable")
        failed = [name for name, (ok, _) in zip(lines, results) if not ok]
        detail = "; ".join(d for _, d in results if d)
        return Match(not failed, detail if not failed else "Not met: " + ", ".join(failed))
    if method == "regex":
        for ln in lines:
            m = re.search(ln, (text or "")[:MAX_TEXT], re.IGNORECASE)
            if m:
                return Match(True, m.group(0)[:120])
        return Match(False)
    if method == "phrase":
        norm = " " + " ".join(_TOKEN_RE.findall(normalize(text))) + " "
        for ln in lines:
            for alt in ln.split("|"):
                p = " ".join(_TOKEN_RE.findall(normalize(alt)))
                if p and f" {p} " in norm:
                    return Match(True, alt.strip())
        return Match(False)
    toks = tokens(text)
    gap = 0 if method == "keyword" else MAX_GAP
    if method == "all_of":
        hits = [_line_matches(ln, toks, gap) for ln in lines]
        if all(hits):
            return Match(True, "; ".join(hits))
        missing = [ln for ln, h in zip(lines, hits) if not h]
        return Match(False, "Missing: " + "; ".join(missing))
    for ln in lines:  # any_of / keyword
        hit = _line_matches(ln, toks, gap)
        if hit:
            return Match(True, hit)
    return Match(False)
