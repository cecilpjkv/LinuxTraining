"""Lightweight rule-based grammar, spelling, clarity, professionalism, tone and empathy checks.

No external services, models or dictionaries: deterministic regular-expression rules and
curated word lists. It catches common support-writing errors; it is not a full grammar checker.
"""
import re

from . import LanguageEvaluator, LanguageResult
from . import lexicon as L

HIGH_EMPATHY = {"agitated", "angry", "extremely_angry", "all_caps", "blaming_company", "business_critical",
                "demanding", "confused", "impatient", "repeated_updates"}

_ED_OK = {"need", "needed", "proceed", "exceed", "succeed", "feed", "speed", "seed", "embed", "shed", "bed", "red",
          "breed", "bleed", "heed", "weed", "indeed", "shred"}

_PARTICIPLE = {"went": "gone", "did": "done", "saw": "seen", "came": "come", "ran": "run", "wrote": "written",
               "took": "taken", "gave": "given", "began": "begun", "broke": "broken", "chose": "chosen",
               "forgot": "forgotten", "spoke": "spoken", "knew": "known", "drove": "driven", "grew": "grown",
               "threw": "thrown", "flew": "flown"}

_AGREE_PLURAL = {"was": "were", "is": "are", "has": "have", "does": "do", "doesn't": "don't"}
_AGREE_SINGULAR = {"were": "was", "are": "is", "have": "has", "don't": "doesn't"}
_SINGULAR_NOUNS = "issue|error|problem|file|setting|record|email|server|plugin|domain|account|website|site|request"
_UNCOUNTABLE = {"informations": "information", "softwares": "software", "advices": "advice",
                "equipments": "equipment", "feedbacks": "feedback", "hardwares": "hardware",
                "knowledges": "knowledge", "furnitures": "furniture", "updation": "update"}
_PARTICIPLE_VERBS = ("fix|update|restore|change|resolve|check|install|upgrade|configure|restart|block|unblock|"
                     "suspend|delete|create|migrate|enable|disable|remove|add")

_VOWEL_SOUND_LETTERS = set("AEFHILMNORSX")
_A_EXCEPTIONS = ("uni", "use", "usa", "usu", "uti", "ure", "uro", "eu", "one", "once", "ute", "ubiq")
_AN_EXCEPTIONS = ("hour", "honest", "honor", "honour", "heir")


def _case_like(src, word):
    return word[:1].upper() + word[1:] if src[:1].isupper() else word


def _is_acronym(word):
    return word.isupper() and len(word) >= 2 or (len(word) <= 5 and not re.search(r"[aeiouy]", word, re.I))


def _article_a(m):
    art, word = m.group(1), m.group(2)
    if _is_acronym(word):
        if word[0].upper() in _VOWEL_SOUND_LETTERS:
            return _case_like(art, "an") + " " + word
        return None
    if word[0].lower() in "aeiou" and not word.lower().startswith(_A_EXCEPTIONS):
        return _case_like(art, "an") + " " + word
    return None


def _article_an(m):
    art, word = m.group(1), m.group(2)
    if _is_acronym(word):
        if word[0].upper() not in _VOWEL_SOUND_LETTERS:
            return _case_like(art, "a") + " " + word
        return None
    if word[0].lower() not in "aeiou" and not word.lower().startswith(_AN_EXCEPTIONS):
        return _case_like(art, "a") + " " + word
    return None


def _third_person(verb):
    v = verb.lower()
    special = {"have": "has", "do": "does", "go": "goes", "be": "is"}
    if v in special:
        return special[v]
    if re.search(r"(s|sh|ch|x|z|o)$", v):
        return verb + "es"
    if re.search(r"[^aeiou]y$", v):
        return verb[:-1] + "ies"
    return verb + "s"


def _future_fix(m):
    conj, subj, verb = m.group(1), m.group(2), m.group(3)
    s = subj.lower()
    if verb.lower() == "be":
        v = "am" if s == "i" else ("are" if s in ("we", "you", "they") else "is")
    elif s in ("he", "she", "it") or s.startswith("the "):
        v = _third_person(verb)
    else:
        v = verb
    return f"{conj} {subj} {v}"


def _participle(word):
    if word == "fix":
        return "fixed"
    return word + ("d" if word.endswith("e") else "ed")


# (id, type, regex, message, replacement: str template | callable(match)->str|None | None)
RULES = [
    ("future-in-time-clause", "grammar",
     re.compile(r"\b(once|when|after|as soon as|until|before)\s+(we|i|you|they|he|she|it|the \w+)\s+will\s+(\w+)", re.I),
     "Incorrect verb construction: use the present tense after '{1}' (e.g. 'once we find', not 'once we will find').",
     _future_fix),
    ("modal-to", "grammar", re.compile(r"\b(can|could|should|must|will|would|may|might)\s+to\s+(\w+)", re.I),
     "Do not use 'to' after '{1}'.", r"\1 \2"),
    ("modal-third-person", "grammar",
     re.compile(r"\b(will|can|could|should|would|must|may|might)\s+(checks|fixes|updates|restores|resolves|provides|"
                r"sends|helps|gets|takes|makes|needs|works|investigates|confirms)\b", re.I),
     "Use the base form of the verb after '{1}'.",
     lambda m: m.group(1) + " " + re.sub(r"(?:(?<=x)es|(?<=sh)es|(?<=ch)es|s)$", "", m.group(2))),
    ("modal-past", "grammar", re.compile(r"\b(will|can|could|should|would|must|may|might|shall)\s+(?:not\s+)?(\w+ed)\b", re.I),
     "Use the base form of the verb after '{1}' (not '{2}').", None),
    ("did-past", "grammar", re.compile(r"\b(did|does|do|didn't|doesn't|don't)\s+(?:not\s+)?(\w+ed)\b", re.I),
     "Use the base form of the verb after '{1}' (not '{2}').", None),
    ("agreement-plural", "grammar", re.compile(r"\b(we|they)\s+(was|is|has|does|doesn't)\b", re.I),
     "Subject/verb agreement: '{1} {2}' should be '{1} " + "{agree_plural}'.",
     lambda m: m.group(1) + " " + _AGREE_PLURAL[m.group(2).lower()]),
    ("agreement-singular", "grammar", re.compile(r"\b(he|she|it)\s+(were|are|have|don't)\b", re.I),
     "Subject/verb agreement: '{1} {2}' should be '{1} {agree_singular}'.",
     lambda m: m.group(1) + " " + _AGREE_SINGULAR[m.group(2).lower()]),
    ("agreement-i", "grammar", re.compile(r"\b(I)\s+(is|are|has)\b"),
     "Subject/verb agreement after 'I'.", lambda m: "I " + {"is": "am", "are": "am", "has": "have"}[m.group(2)]),
    ("there-is-plural", "grammar",
     re.compile(r"\b(there)\s+(is|was)\s+(many|several|multiple|few|two|three|four|five|numerous)\b", re.I),
     "Use 'there {plural}' with a plural noun.",
     lambda m: f"{m.group(1)} {'are' if m.group(2).lower() == 'is' else 'were'} {m.group(3)}"),
    ("this-plural", "grammar",
     re.compile(r"\b(this)\s+(issues|errors|problems|files|settings|records|emails|servers|plugins|domains|accounts)\b", re.I),
     "Use 'these' with a plural noun.", lambda m: _case_like(m.group(1), "these") + " " + m.group(2)),
    ("these-singular", "grammar", re.compile(rf"\b(these|those)\s+({_SINGULAR_NOUNS})\b(?!\s+[a-z]{{3,}}s\b)", re.I),
     "Use 'this/that' with a singular noun.",
     lambda m: _case_like(m.group(1), "this" if m.group(1).lower() == "these" else "that") + " " + m.group(2)),
    ("participle", "grammar", re.compile(r"\b(have|has|had)\s+(" + "|".join(_PARTICIPLE) + r")\b", re.I),
     "Use the past participle after '{1}'.", lambda m: m.group(1) + " " + _PARTICIPLE[m.group(2).lower()]),
    ("passive-missing-ed", "grammar", re.compile(rf"\b(is|are|was|were|been|be|being|has|have|had)\s+({_PARTICIPLE_VERBS})\b(?!\s+(?:to|of)\b)", re.I),
     "Missing past participle: '{1} {2}' should be '{1} {participle}'.",
     lambda m: m.group(1) + " " + _participle(m.group(2).lower())),
    ("article-a", "grammar", re.compile(r"\b(a)\s+([A-Za-z][\w-]*)", re.I),
     "Use 'an' before a vowel sound.", _article_a),
    ("article-an", "grammar", re.compile(r"\b(an)\s+([A-Za-z][\w-]*)", re.I),
     "Use 'a' before a consonant sound.", _article_an),
    ("could-of", "grammar", re.compile(r"\b(could|should|would|must|might)\s+of\b", re.I),
     "'{1} of' should be '{1} have'.", r"\1 have"),
    ("than-then", "grammar",
     re.compile(r"\b(more|less|better|rather|other|faster|slower|higher|lower|greater|fewer|bigger|smaller)\s+then\b", re.I),
     "Use 'than' for comparisons.", r"\1 than"),
    ("your-welcome", "grammar", re.compile(r"\b(your) welcome\b", re.I), "'your welcome' should be 'you're welcome'.",
     lambda m: _case_like(m.group(1), "you're") + " welcome"),
    ("its-contraction", "grammar",
     re.compile(r"\b(its)\s+(been|a|an|not|working|down|up|now|currently|still|already|fixed|resolved|possible|likely)\b", re.I),
     "Use 'it's' (it is / it has) here.", lambda m: _case_like(m.group(1), "it's") + " " + m.group(2)),
    ("its-possessive", "grammar",
     re.compile(r"\b(it's)\s+(own|configuration|settings|status|content|files|value|owner|permissions)\b", re.I),
     "Use the possessive 'its' (no apostrophe).", lambda m: _case_like(m.group(1), "its") + " " + m.group(2)),
    ("uncountable", "grammar",
     re.compile(r"\b(" + "|".join(_UNCOUNTABLE) + r")\b", re.I),
     "'{1}' is not used in this form in standard English.", lambda m: _case_like(m.group(1), _UNCOUNTABLE[m.group(1).lower()])),
    ("preposition-discuss", "grammar", re.compile(r"\b(discuss)\s+about\b", re.I), "'discuss' does not take 'about'.", r"\1"),
    ("redundant-back", "style", re.compile(r"\b(revert|reply|return)\s+back\b", re.I), "'back' is redundant after '{1}'.", r"\1"),
    ("explain-me", "grammar", re.compile(r"\b(explain)\s+(me|us|you)\b(?!\s+(?:to|how|why|what))", re.I),
     "Use 'explain to {2}'.", r"\1 to \2"),
    ("since-duration", "grammar",
     re.compile(r"\b(since)\s+((?:\d+|two|three|four|five|few|several|many)\s+(?:minutes|hours|days|weeks|months))\b", re.I),
     "Use 'for' with a duration ('for 2 days'), 'since' with a point in time.", lambda m: _case_like(m.group(1), "for") + " " + m.group(2)),
    ("depend-of", "grammar", re.compile(r"\b(depends?|depending)\s+of\b", re.I), "Use '{1} on'.", r"\1 on"),
    ("aware-about", "grammar", re.compile(r"\b(aware)\s+about\b", re.I), "Use 'aware of'.", r"\1 of"),
    ("lowercase-i", "capitalization", re.compile(r"(?<![\w.'/-])(i)(?=\s|'m|'ve|'ll|'d)"),
     "The pronoun 'I' is always capitalised.", "I"),
    ("repeated-word", "grammar", re.compile(r"\b(\w+)\s+\1\b(?<!\bthat that)(?<!\bhad had)", re.I),
     "Repeated word: '{1} {1}'.", r"\1"),
    ("space-before-punct", "punctuation", re.compile(r"(\w)\s+([,!?;:]|\.(?!\w))"),
     "Remove the space before '{2}'.", r"\1\2"),
    ("missing-space-comma", "punctuation", re.compile(r"(\w),(?=[A-Za-z])"), "Add a space after the comma.", r"\1, "),
    ("missing-space-period", "punctuation", re.compile(r"([a-z]{2})\.(?=[A-Z][a-z])"), "Add a space after the full stop.", r"\1. "),
    ("repeated-punct", "punctuation", re.compile(r"([!?,])\1+|[!?]{2,}"), "Avoid repeated punctuation.",
     lambda m: m.group(0)[0]),
]


def _split_sentences(text):
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        out.extend(s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", line) if s.strip())
    return out


def _words(text):
    return re.findall(r"[A-Za-z][A-Za-z'-]*", text)


def _fmt(msg, m):
    vals = {"agree_plural": "", "agree_singular": "", "participle": "", "plural": "are"}
    groups = m.groups()
    if m.re.pattern.startswith(r"\b(we|they)"):
        vals["agree_plural"] = _AGREE_PLURAL.get(groups[1].lower(), "")
    if m.re.pattern.startswith(r"\b(he|she|it)"):
        vals["agree_singular"] = _AGREE_SINGULAR.get(groups[1].lower(), "")
    if "participle" in msg and len(groups) >= 2:
        vals["participle"] = _participle(groups[1].lower())
    for i, g in enumerate(groups, 1):
        vals[str(i)] = g or ""
    return re.sub(r"\{(\w+)\}", lambda x: vals.get(x.group(1), x.group(0)), msg)


def _greeting_or_closing(sentence):
    words = sentence.split()
    return len(words) <= 4 or sentence.rstrip().endswith(",")


class BuiltinEvaluator(LanguageEvaluator):
    name = "builtin"

    def evaluate(self, response, context=None):
        context = context or {}
        text = (response or "").replace("\r\n", "\n")
        issues, suggestions = [], []
        sentences = _split_sentences(text)
        words = _words(text)
        n_words = len(words)

        # --- grammar / punctuation / capitalisation rules, with per-sentence suggestions ---
        for s in sentences:
            edits = []  # (start, end, replacement) on the original sentence
            for rid, typ, rx, msg, repl in RULES:
                for m in list(rx.finditer(s)):
                    if rid in ("modal-past", "did-past") and m.group(2).lower() in _ED_OK:
                        continue
                    replacement = None
                    if callable(repl):
                        replacement = repl(m)
                        if replacement is None:
                            continue
                    elif repl is not None:
                        replacement = m.expand(repl)
                    issues.append({"type": typ, "rule": rid, "message": _fmt(msg, m), "excerpt": m.group(0),
                                   "suggestion": replacement})
                    if replacement is not None:
                        edits.append((m.start(), m.end(), replacement))
            fixed, pos = "", 0
            for start, end, replacement in sorted(edits):
                if start < pos:  # overlapping edit from another rule; keep the first
                    continue
                fixed += s[pos:start] + replacement
                pos = end
            fixed += s[pos:]
            # sentence-level checks
            bullet = re.match(r"\s*(?:[-*\u2022]|\d+[.)])\s", s)
            first = re.search(r"[A-Za-z]", s)
            if (first and first.start() == 0 and s[0].islower() and len(s.split()) >= 4
                    and re.search(r"[.!?]$", s) and not re.match(r"[a-z]+\.[a-z]", s)):
                issues.append({"type": "capitalization", "rule": "sentence-start",
                               "message": "Start the sentence with a capital letter.", "excerpt": s[:40], "suggestion": None})
                fixed = fixed[0].upper() + fixed[1:]
            if (len(s.split()) >= 6 and not bullet and not re.search(r"[.!?:)\]\"']\s*$", s)
                    and not s.rstrip().endswith(",")):
                issues.append({"type": "punctuation", "rule": "end-punctuation",
                               "message": "The sentence should end with a full stop.", "excerpt": s[-40:], "suggestion": None})
                fixed = fixed.rstrip() + "."
            if re.match(r"(?i)(because|although|though|whereas|unless|which)\b", s) and "," not in s and len(s.split()) <= 15:
                issues.append({"type": "grammar", "rule": "fragment",
                               "message": "Possible sentence fragment: this clause needs a main clause.",
                               "excerpt": s, "suggestion": None})
            content = [w.lower() for w in _words(s) if len(w) >= 4 and w.lower() not in L.STOPWORDS]
            for w in sorted({w for w in content if content.count(w) > 1}):
                issues.append({"type": "style", "rule": "repetition",
                               "message": f"'{w}' is unnecessarily repeated in this sentence; consider a pronoun or a more precise word.",
                               "excerpt": s, "suggestion": None})
            if len(s.split()) > 35:
                issues.append({"type": "clarity", "rule": "long-sentence",
                               "message": "Very long sentence; consider splitting it.", "excerpt": s[:60] + "…",
                               "suggestion": None})
            if fixed != s:
                suggestions.append(fixed)

        # --- spelling ---
        spelling = 0
        for w in words:
            key = w.lower()
            if key in L.SPELLING:
                spelling += 1
                issues.append({"type": "spelling", "rule": "misspelling", "message": f"Spelling: '{w}' should be '{L.SPELLING[key]}'.",
                               "excerpt": w, "suggestion": L.SPELLING[key]})
            elif re.search(r"([a-z])\1\1", key):
                spelling += 1
                issues.append({"type": "spelling", "rule": "triple-letter", "message": f"Possible typo: '{w}'.",
                               "excerpt": w, "suggestion": None})

        # --- clarity ---
        clarity = 1.0
        if n_words < 20:
            clarity -= 0.3
            issues.append({"type": "clarity", "rule": "too-short", "message": "The response is very short and may be incomplete.",
                           "excerpt": "", "suggestion": None})
        elif n_words > 450:
            clarity -= 0.3
            issues.append({"type": "clarity", "rule": "too-long", "message": "The response is long; keep only what the customer needs.",
                           "excerpt": "", "suggestion": None})
        elif n_words > 300:
            clarity -= 0.15
            issues.append({"type": "clarity", "rule": "long", "message": "The response is fairly long; consider making it more concise.",
                           "excerpt": "", "suggestion": None})
        long_sentences = sum(1 for i in issues if i["rule"] == "long-sentence")
        clarity -= min(0.3, 0.1 * long_sentences)
        if sentences and n_words / len(sentences) > 25:
            clarity -= 0.1
        low = text.lower()
        filler_hits = 0
        for phrase, better in L.FILLER.items():
            if phrase in low:
                filler_hits += 1
                issues.append({"type": "style", "rule": "filler",
                               "message": f"Wordy phrase '{phrase}'" + (f"; use '{better}'." if better else "; it can be removed."),
                               "excerpt": phrase, "suggestion": better or None})
        clarity -= min(0.2, 0.05 * filler_hits)
        clarity -= min(0.2, 0.05 * sum(1 for i in issues if i["rule"] == "repetition"))

        # --- professionalism ---
        prof = 1.0
        slang = sorted({m.group(0) for m in L.SLANG.finditer(text)})
        for s_ in slang:
            issues.append({"type": "professionalism", "rule": "informal", "message": f"Informal wording: '{s_}'.",
                           "excerpt": s_, "suggestion": None})
        prof -= min(0.6, 0.15 * len(slang))
        if re.search(r"[\U0001F300-\U0001FAFF☀-➿]|[:;]-?[)(DP]", text):
            prof -= 0.15
            issues.append({"type": "professionalism", "rule": "emoji", "message": "Avoid emojis and emoticons.",
                           "excerpt": "", "suggestion": None})
        rude = sorted({m.group(0) for m in L.RUDE.finditer(text)})
        for r in rude:
            issues.append({"type": "tone", "rule": "rude", "message": f"Condescending or rude wording: '{r}'.",
                           "excerpt": r, "suggestion": None})
        prof -= min(0.6, 0.25 * len(rude))
        caps = [w for w in words if len(w) >= 4 and w.isupper() and w.upper() not in L.ACRONYMS]
        if len(caps) >= 2:
            prof -= 0.2
            issues.append({"type": "tone", "rule": "caps", "message": "Avoid writing in capital letters; it reads as shouting.",
                           "excerpt": " ".join(caps[:5]), "suggestion": None})
        exclaims = text.count("!")
        if exclaims > 1:
            prof -= 0.1
        if not L.GREETING.search(text):
            prof -= 0.1
            issues.append({"type": "professionalism", "rule": "greeting", "message": "Consider opening with a greeting.",
                           "excerpt": "", "suggestion": None})
        if not L.CLOSING.search(text):
            prof -= 0.05
            issues.append({"type": "professionalism", "rule": "closing", "message": "Consider ending with a professional closing.",
                           "excerpt": "", "suggestion": None})

        # --- tone ---
        tone = 1.0
        dismissive = sorted({m.group(0) for m in L.DISMISSIVE.finditer(text)})
        for d in dismissive:
            issues.append({"type": "tone", "rule": "dismissive", "message": f"Dismissive wording: '{d}'.",
                           "excerpt": d, "suggestion": None})
        blame = sorted({m.group(0) for m in L.BLAME.finditer(text)})
        for b in blame:
            issues.append({"type": "tone", "rule": "blame", "message": f"Blaming wording: '{b}'.", "excerpt": b, "suggestion": None})
        tone -= min(0.75, 0.25 * len(dismissive) + 0.25 * len(rude) + 0.2 * len(blame))
        if len(caps) >= 2:
            tone -= 0.15
        if exclaims > 1:
            tone -= 0.1
            issues.append({"type": "tone", "rule": "exclamation", "message": "Avoid multiple exclamation marks.",
                           "excerpt": "", "suggestion": None})
        if not L.POLITE.search(text):
            tone -= 0.1

        # --- empathy ---
        markers = sum(1 for r in L.EMPATHY if r.search(text))
        personalities = set(context.get("personalities") or [])
        need = 2 if personalities & HIGH_EMPATHY else 1
        empathy = min(1.0, markers / need) if markers else (0.5 if need == 1 else 0.0)
        empathy -= min(0.5, 0.25 * len(dismissive) + 0.25 * len(blame))
        if markers == 0:
            issues.append({"type": "empathy", "rule": "no-empathy",
                           "message": "No empathy shown; acknowledge how the situation affects the customer.",
                           "excerpt": "", "suggestion": None})
        elif markers < need:
            issues.append({"type": "empathy", "rule": "low-empathy",
                           "message": "This customer is upset; show more empathy and acknowledge their concern.",
                           "excerpt": "", "suggestion": None})

        grammar_issues = sum(1 for i in issues if i["type"] == "grammar")
        mech_issues = sum(1 for i in issues if i["type"] in ("punctuation", "capitalization"))
        grammar = 1 - 0.15 * grammar_issues - 0.075 * mech_issues
        spelling_score = 1 - 0.2 * spelling

        clamp = lambda v: round(max(0.0, min(1.0, v)), 3)  # noqa: E731
        return LanguageResult(
            grammar_score=clamp(grammar), spelling_score=clamp(spelling_score), clarity_score=clamp(clarity),
            professionalism_score=clamp(prof), tone_score=clamp(tone), empathy_score=clamp(empathy),
            issues=issues, suggestions=suggestions,
        )
