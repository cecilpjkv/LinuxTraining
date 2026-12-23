"""Does a reply sound like a chatbot, or is it too technical for this client? Fixed rules, no AI."""
import re

from .language import lexicon
from .scoring import conduct  # noqa: F401  (loads language.lexicon)

STRONG, WEAK, LIMIT = 3, 1, 3
_AI = [(re.compile(rx, re.I | re.M), points, what) for rx, points, what in [
    (r"\bas an? (?:ai|artificial intelligence|language model|virtual assistant)\b", STRONG, "says it is an AI"),
    (r"\[(?:your|customer|client|agent|company|insert)[^\]\n]{0,30}\]", STRONG, "unfilled placeholder"),
    (r"\b(?:sure|certainly|of course)[!,.]? here(?:'s| is| are) (?:a|an|the|your|some)\b", STRONG, "chatbot opening"),
    (r"\bhere(?:'s| is) (?:a|the) (?:detailed |quick |step-by-step |comprehensive |concise )?(?:breakdown|response|draft|summary of|professional (?:reply|response))\b", STRONG, "chatbot opening"),
    (r"\bwould you like me to (?:draft|rewrite|generate|expand|make it)\b", STRONG, "chatbot question"),
    (r"^\s*#{1,4} \S", STRONG, "Markdown heading"),
    (r"\*\*[^*\n]+\*\*", STRONG, "Markdown bold"),
    (r"^\s*(?:[-*•]|\d+\.)?\s*[\u2705\u274C\u26A0\U0001F300-\U0001FAFF]", STRONG, "emoji bullets"),
    (r"^\s*```", 2, "code fence"),
    (r"\bi hope this (?:message|email|e-mail) finds you well\b", 2, "stock phrase"),
    (r"\b(?:delve|seamless(?:ly)?|leverag(?:e|ing)|robust|holistic|multifaceted|ever-evolving|tapestry)\b", WEAK, "chatbot word"),
    (r"\brest assured\b", WEAK, "stock phrase"),
    (r"\b(?:please )?(?:do not|don't) hesitate to\b", WEAK, "stock phrase"),
    (r"\b(?:furthermore|moreover|additionally),", WEAK, "stock phrase"),
    (r"\bit(?:'s| is) (?:important|worth) (?:to note|noting)\b", WEAK, "stock phrase"),
    (r"\bi (?:completely |fully |totally )?understand (?:how|that this can be) (?:frustrating|inconvenien\w+|concerning)\b", WEAK, "stock phrase"),
    (r"\bwe (?:truly |sincerely |greatly )(?:value|appreciate|apologi[sz]e)\b", WEAK, "stock phrase"),
    (r"\bthank you for (?:reaching out|bringing this to our attention)\b", WEAK, "stock phrase"),
    (r"\bi(?:'d| would) be (?:more than )?happy to assist\b", WEAK, "stock phrase"),
    (r"\b(?:in conclusion|to summarize|in summary),", WEAK, "stock phrase"),
    (r"\w ?\u2014 ?\w", WEAK, "long dash"),
]]
_COMMAND = re.compile(r"(?:^|\s)(?:sudo |\$ |# )?((?:systemctl|journalctl|nginx|apachectl|mysql|mysqldump|psql|exim|postqueue|postconf|firewall-cmd|iptables|csf|chmod|chown|"
                      r"grep|awk|sed|tail|cat|dig|curl|ssh|rsync|df|du|lsof|ss|top|ps|kill|restorecon|semanage|dnf|yum|apt|docker|kubectl)\s+-{0,2}[\w/][^\n,.;]*)", re.M)
_PATH = re.compile(r"(?<![\w/:.])/(?:etc|var|usr|opt|srv|home|proc|run|dev|root)/[\w./-]+")
_EXPLAINED = re.compile(r"\b(which means|in other words|in simple (?:terms|words)|this means|that is,|i\.e\.|simply put)\b", re.I)
TERMS = {"non_technical": 4, "basic_technical": 7}  # technical words in one message this client still follows


def ai_signs(text: str) -> list[str]:
    """What makes the text sound like a chatbot; empty while the signs are too weak to be sure."""
    hits = [(points, what, m.group(0).strip()) for rx, points, what in _AI if (m := rx.search(text))]
    return [f"{what}: \u201c{found[:60]}\u201d" for _, what, found in hits] if sum(h[0] for h in hits) >= LIMIT else []


def _terms(text: str) -> set[str]:
    return {t.lower() for t in lexicon.jargon_terms(text)} | {m.group(1).split()[0] + " \u2026" for m in _COMMAND.finditer(text)} | set(_PATH.findall(text))


def too_technical(text: str, level: str | None, known: str = "") -> list[str]:
    """The technical words that are too many for this client. `known`: words from the client or the finding itself do not count."""
    if level not in TERMS:
        return []
    terms = sorted(_terms(text) - _terms(known))
    return terms if len(terms) > TERMS[level] + (3 if _EXPLAINED.search(text) else 0) else []
