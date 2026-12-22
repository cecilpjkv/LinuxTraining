"""Scoring of written client replies, taken over from the TrainingResponsesSE project (matching, language and tone rules
unchanged; the database access was removed). Deterministic, no AI."""
from .scoring import conduct, evaluate, language_quality, lexicon_terms, quotes, wording  # noqa: F401
