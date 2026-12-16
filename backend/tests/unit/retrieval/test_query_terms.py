from app.retrieval.query_terms import build_tsquery, query_terms


def test_query_terms_splits_camel_case_and_keeps_whole_identifier() -> None:
    assert query_terms("Where is getUserById?") == ["getuserbyid", "get", "user", "id"]


def test_query_terms_splits_snake_case() -> None:
    assert query_terms("parse_config") == ["parse_config", "parse", "config"]


def test_query_terms_keeps_paths_whole() -> None:
    terms = query_terms("what handles /api/users in app/main.py")
    assert "/api/users" in terms
    assert "app/main.py" in terms
    assert "handles" in terms


def test_query_terms_drops_stopwords() -> None:
    assert query_terms("what is the of how") == []


def test_build_tsquery_ors_quoted_terms() -> None:
    assert build_tsquery("UserService create") == "'userservice' | 'user' | 'service' | 'create'"


def test_build_tsquery_neutralises_operators_and_quotes() -> None:
    query = build_tsquery("o'brien & !foo :* \\bar | (baz)")
    assert "&" not in query.replace("' | '", "")
    assert query == "'brien' | 'foo' | 'bar' | 'baz'"


def test_build_tsquery_empty_when_nothing_searchable() -> None:
    assert build_tsquery("?? !! the") == ""


def test_build_tsquery_adds_extra_terms_once() -> None:
    assert build_tsquery("routes", ("routes", "api")) == "'routes' | 'api'"


def test_build_tsquery_all_requires_every_word_whole_or_by_parts() -> None:
    assert build_tsquery("UserService create", mode="all") == (
        "('userservice' | ('user' & 'service')) & 'create'"
    )


def test_build_tsquery_all_keeps_paths_whole_and_skips_stopwords() -> None:
    assert build_tsquery("what handles /api/users", mode="all") == "'handles' & '/api/users'"


def test_build_tsquery_single_word_is_the_same_in_both_modes() -> None:
    assert build_tsquery("auth", mode="all") == build_tsquery("auth") == "'auth'"


def test_build_tsquery_all_empty_when_nothing_searchable() -> None:
    assert build_tsquery("?? !! the", mode="all") == ""


def test_build_tsquery_all_neutralises_operators_and_dedupes_words() -> None:
    assert build_tsquery("o'brien & !foo | foo", mode="all") == "'brien' & 'foo'"


def test_build_tsquery_all_appends_extra_terms() -> None:
    assert build_tsquery("routes", ("routes", "api"), mode="all") == "'routes' & 'api'"
