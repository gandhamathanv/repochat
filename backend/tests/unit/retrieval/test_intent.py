import pytest

from app.retrieval.intent import classify_intent


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("What API endpoints does it expose?", "endpoints"),
        ("list all routes", "endpoints"),
        ("Which URL handles login?", "endpoints"),
        ("What are its dependencies?", "dependencies"),
        ("which library is used for HTTP and what version?", "dependencies"),
        ("Give me an overview of the architecture", "structure"),
        ("How is the folder layout organised?", "structure"),
        ("How does UserService.create validate emails?", "code"),
        ("where is parse_config defined", "code"),
    ],
)
def test_classify_intent_keyword_rules(question: str, intent: str) -> None:
    assert classify_intent(question) == intent
