"""Fixed option lists used by forms and validation. Training content itself lives in the database."""

DIFFICULTIES = [("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard"), ("expert", "Expert")]

TECH_LEVELS = [
    ("non_technical", "Non-technical"),
    ("basic_technical", "Basic technical"),
    ("technical", "Technical"),
    ("highly_technical", "Highly technical"),
]

PERSONALITIES = [
    ("calm", "Calm"),
    ("normal", "Normal"),
    ("impatient", "Impatient"),
    ("agitated", "Agitated"),
    ("angry", "Angry"),
    ("extremely_angry", "Extremely angry"),
    ("technical", "Technical"),
    ("non_technical", "Non-technical"),
    ("confused", "Confused"),
    ("demanding", "Demanding"),
    ("repeated_updates", "Repeatedly requesting updates"),
    ("business_critical", "Business-critical customer"),
    ("all_caps", "ALL CAPS customer"),
    ("blaming_company", "Blaming the company"),
]

CASE_CATEGORIES = ["Linux", "Web Server", "PHP / Applications", "Database", "Email", "DNS", "Security", "Hosting"]

CASE_STATUSES = [("draft", "Draft"), ("published", "Published"), ("archived", "Archived")]

LABELS = {k: v for k, v in DIFFICULTIES + TECH_LEVELS + PERSONALITIES + CASE_STATUSES}


def label(key):
    return LABELS.get(key, key)


def personality_labels(value):
    return ", ".join(label(p) for p in (value or "").split(",") if p)

ITEM_CATEGORIES = [
    ("technical", "Technical"),
    ("information", "Information"),
    ("empathy", "Empathy"),
    ("professionalism", "Professionalism"),
    ("communication", "Communication"),
    ("sop", "SOP"),
    ("next_step", "Next Step"),
    ("customer_handling", "Customer Handling"),
]

MATCH_METHODS = [
    ("any_of", "Any of (one pattern per line)"),
    ("all_of", "All of (every line must match)"),
    ("keyword", "Keyword (whole word)"),
    ("phrase", "Exact phrase"),
    ("regex", "Regular expression"),
    ("language", "Language check"),
    ("manual", "Manual review"),
]

# Built-in checks usable with the "language" match method (implemented in app/tone.py).
LANGUAGE_CHECKS = [
    ("acknowledge_concern", "Acknowledges the customer's concern"),
    ("empathy", "Shows empathy"),
    ("apologize", "Apologises for the inconvenience"),
    ("reassurance", "Reassures the customer"),
    ("next_step", "Gives a clear next step"),
    ("update_commitment", "Commits to an update / follow-up"),
    ("business_impact", "Acknowledges business impact"),
    ("calm", "Stays calm (no shouting, no excessive exclamation)"),
    ("no_blame", "Does not blame the customer or third parties"),
    ("avoid_jargon", "Avoids unnecessary technical jargon"),
    ("technical_detail", "Provides technical detail"),
    ("greeting", "Opens with a greeting"),
    ("closing", "Ends with a professional closing"),
    ("concise", "Is concise"),
]

LABELS.update({k: v for k, v in ITEM_CATEGORIES + MATCH_METHODS + LANGUAGE_CHECKS})

# Value sources for scoring categories. 'items' = only the items mapped to the category.
SCORING_SOURCES = [
    ("items", "Items only"),
    ("grammar", "Grammar & spelling"),
    ("clarity", "Clarity"),
    ("professionalism", "Professionalism"),
    ("tone", "Tone"),
    ("empathy", "Empathy"),
    ("customer_handling", "Customer handling (personality / technical level)"),
    ("response_time", "Response time"),
]

# Item category -> default scoring key, used when the case has no scoring category with the same key.
CATEGORY_TO_SCORING_KEY = {
    "technical": "technical", "information": "information", "empathy": "empathy",
    "professionalism": "professionalism", "communication": "clarity", "sop": "technical",
    "next_step": "customer_handling", "customer_handling": "customer_handling",
}

ATTEMPT_STATUSES = [("started", "Started"), ("submitted", "Submitted"), ("timed_out", "Timed Out"),
                    ("completed", "Completed")]

LABELS.update({k: v for k, v in ATTEMPT_STATUSES})
