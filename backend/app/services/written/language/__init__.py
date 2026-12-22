"""Language evaluation, isolated from the scoring engine.

An evaluator implements `evaluate(response, context) -> LanguageResult`. The default is the
lightweight built-in rule-based checker. Another provider (a local grammar engine, an external
API) can be plugged in by setting LANGUAGE_EVALUATOR to "package.module:ClassName"; if it raises,
the attempt is still stored and scored, the language result is marked failed and the attempt is
flagged for admin review.
"""
import importlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LanguageResult:
    grammar_score: float
    spelling_score: float
    clarity_score: float
    professionalism_score: float
    tone_score: float
    empathy_score: float
    issues: list = field(default_factory=list)       # dicts: type, message, excerpt, suggestion
    suggestions: list = field(default_factory=list)  # improved sentences (feedback only)

    def metrics(self):
        """Values used by scoring categories (0..1)."""
        return {
            "grammar": round((self.grammar_score + self.spelling_score) / 2, 3),
            "clarity": self.clarity_score,
            "professionalism": self.professionalism_score,
            "tone": self.tone_score,
            "empathy": self.empathy_score,
        }


class LanguageEvaluator(ABC):
    name = "base"

    @abstractmethod
    def evaluate(self, response, context=None):
        """context: optional dict with 'technical_level' and 'personalities' (list)."""


def get_evaluator(spec="builtin"):
    if spec in (None, "", "builtin"):
        from .builtin import BuiltinEvaluator
        return BuiltinEvaluator()
    module, _, cls = spec.partition(":")
    return getattr(importlib.import_module(module), cls)()
