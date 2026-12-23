"""Scoring of written client replies, taken over from the TrainingResponsesSE project (matching, language and tone rules
unchanged; the database access was removed). Deterministic, no AI."""
from .scoring import conduct, evaluate, language_quality, lexicon_terms, quotes, wording  # noqa: F401
from .matching import stem  # noqa: F401
from .style import ai_signs, too_technical  # noqa: F401
