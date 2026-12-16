"""Keyword-rule intent detection: decides whether repo-fact chunks (routes, manifests, file tree)
should be put in front of code chunks. Deliberately simple and explainable."""

import re

from app.retrieval.interfaces import QueryIntent

_RULES: tuple[tuple[QueryIntent, re.Pattern[str]], ...] = (
    ("endpoints", re.compile(r"\b(endpoints?|routes?|routing|apis?|urls?)\b", re.IGNORECASE)),
    (
        "dependencies",
        re.compile(
            r"\b(dependenc\w*|packages?|librar(y|ies)|versions?|requirements)\b", re.IGNORECASE
        ),
    ),
    (
        "structure",
        re.compile(r"\b(structure|architecture|folders?|layout|overview)\b", re.IGNORECASE),
    ),
)


def classify_intent(question: str) -> QueryIntent:
    for intent, pattern in _RULES:
        if pattern.search(question):
            return intent
    return "code"
