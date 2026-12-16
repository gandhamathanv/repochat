"""Fake secrets are assembled by concatenation so scanners don't flag this file."""

import time

import pytest

from app.ingestion.fact_extractors.routes import python_routes
from app.ingestion.secret_maskers.none import identity
from app.ingestion.secret_maskers.regex import MASK, mask_secrets

AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
GITHUB_TOKEN = "ghp_" + "a1" * 18
GITHUB_PAT = "github_pat_" + "B2" * 20
GOOGLE_KEY = "AIza" + "x" * 35
SLACK_TOKEN = "xoxb-" + "1234567890-abcdef"


@pytest.mark.parametrize("secret", [AWS_KEY, GITHUB_TOKEN, GITHUB_PAT, GOOGLE_KEY, SLACK_TOKEN])
def test_known_token_formats_are_masked(secret: str) -> None:
    masked = mask_secrets(f"client = connect(key={secret})")
    assert secret not in masked
    assert MASK in masked


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ('password = "hunter22"', "hunter22"),
        ("API_KEY='abcd1234'", "abcd1234"),
        ('"client_secret": "s3cr3t-value"', "s3cr3t-value"),
        ('db_password := "p4ssw0rd"', "p4ssw0rd"),
        ("token: 'abcdefgh'", "abcdefgh"),
    ],
)
def test_quoted_secret_assignments_are_masked(line: str, value: str) -> None:
    masked = mask_secrets(line)
    assert value not in masked
    assert masked == line.replace(value, MASK)


@pytest.mark.parametrize(
    "line",
    [
        "token = None",
        'password = os.environ["DB_PASSWORD"]',
        "secret = get_secret()",
        "max_tokens = 1024",
        'name = "hello world"',
    ],
)
def test_non_literal_or_unrelated_values_are_untouched(line: str) -> None:
    assert mask_secrets(line) == line


def test_private_key_block_is_masked_and_line_count_kept() -> None:
    block = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nAbCd\nEfGh\n-----END RSA PRIVATE KEY-----"
    text = f"before\n{block}\nafter"
    masked = mask_secrets(text)
    assert "MIIEow" not in masked
    assert MASK in masked
    assert masked.count("\n") == text.count("\n")
    assert masked.splitlines()[-1] == "after"


def test_none_masker_returns_text_unchanged() -> None:
    assert identity(f"key={AWS_KEY}") == f"key={AWS_KEY}"


OPENAI_KEY = "sk-" + "A1b2" * 12
OPENAI_PROJECT_KEY = "sk-proj-" + "Zy9_" * 10
ANTHROPIC_KEY = "sk-ant-" + "api03-" + "Q" * 30
STRIPE_KEY = "sk_" + "live_" + "a1B2c3D4e5F6g7H8"
STRIPE_RESTRICTED = "rk_" + "live_" + "a1B2c3D4e5F6g7H8"
JWT = "eyJ" + "hbGciOiJIUzI1" + ".eyJ" + "zdWIiOiIxMjM0" + "." + "SflKxwRJSMeKKF2QT4"


@pytest.mark.parametrize(
    "secret",
    [OPENAI_KEY, OPENAI_PROJECT_KEY, ANTHROPIC_KEY, STRIPE_KEY, STRIPE_RESTRICTED, JWT],
)
def test_more_token_formats_are_masked(secret: str) -> None:
    masked = mask_secrets(f"value: {secret} # end")
    assert secret not in masked
    assert MASK in masked


def test_authorization_bearer_token_is_masked_but_prose_is_not() -> None:
    header = 'curl -H "Authorization: Bearer abcDEF1234567890xyz" https://x'
    assert mask_secrets(header) == f'curl -H "Authorization: Bearer {MASK}" https://x'
    prose = "Bearer authentication is described below"
    assert mask_secrets(prose) == prose
    template = 'headers = {"Authorization": f"Bearer {token}"}'
    assert mask_secrets(template) == template


@pytest.mark.parametrize(
    ("line", "masked"),
    [
        ("password: hunter22", f"password: {MASK}"),
        ("  POSTGRES_PASSWORD: postgres", f"  POSTGRES_PASSWORD: {MASK}"),
        ("- db_password: s3cret!", f"- db_password: {MASK}"),
        ("export API_KEY=abcd1234", f"export API_KEY={MASK}"),
        ("aws_secret_access_key = wJalrXUtnFEMI/K7MDENG", f"aws_secret_access_key = {MASK}"),
        ("db.password=hunter22  # prod", f"db.password={MASK}  # prod"),
        ("PASSWORD=postgres", f"PASSWORD={MASK}"),
    ],
)
def test_unquoted_secret_values_are_masked(line: str, masked: str) -> None:
    assert mask_secrets(line) == masked


@pytest.mark.parametrize(
    "line",
    [
        "password:",
        "password: ",
        "password: ${DB_PASSWORD}",
        "password: <your-password>",
        "password: {{ .Values.password }}",
        "password: null",
        "token = None",
        "password = os.environ.get('X')",
        "password = getenv('X')",
        "password: str,",
        "password: string;",
        "self.api_key = api_key",
        "token = token",
        "max_tokens: 1024x",
        "token_url: https://example.com/oauth",
        "PWD=/home/user",
        "password_file: /run/secrets/db",
    ],
)
def test_unquoted_lookups_placeholders_and_code_are_untouched(line: str) -> None:
    assert mask_secrets(line) == line


def test_uri_password_is_masked_but_user_and_host_stay() -> None:
    text = "DATABASE_URL = postgresql://admin:hunter22@db.internal:5432/app"
    assert mask_secrets(text) == f"DATABASE_URL = postgresql://admin:{MASK}@db.internal:5432/app"
    for harmless in ["https://example.com:8080/path", "ssh://git@host/repo", "redis://:@h"]:
        assert mask_secrets(harmless) == harmless
    assert mask_secrets("postgres://u:${PASS}@h/db") == "postgres://u:${PASS}@h/db"


def test_masking_keeps_line_count_for_multiline_inputs() -> None:
    pem = "-----BEGIN PRIVATE KEY-----\nAAA\nBBB\n-----END PRIVATE KEY-----"
    text = f"a: 1\npassword: hunter22\n{pem}\nk={AWS_KEY}\n"
    assert mask_secrets(text).count("\n") == text.count("\n")


def test_two_private_keys_in_one_text_are_both_masked() -> None:
    block = "-----BEGIN PRIVATE KEY-----\nSECRETBODY\n-----END PRIVATE KEY-----"
    masked = mask_secrets(f"{block}\nmiddle\n{block}")
    assert "SECRETBODY" not in masked
    assert "middle" in masked


@pytest.mark.parametrize(
    "hostile",
    [
        "a." * 250_000,
        "-----BEGIN PRIVATE KEY-----" * 18_000,
        "-----BEGIN PRIVATE KEY-----\n" + "A" * 500_000,
        "password" * 60_000,
        'password="a' * 40_000,
        "://a" * 125_000,
        "password: " * 50_000,
        "Authorization: Bearer " * 20_000,
    ],
    ids=["dots", "pem-repeated", "pem-unterminated", "keyword", "quote", "uri", "kv", "bearer"],
)
def test_masking_hostile_500kb_input_is_fast(hostile: str) -> None:
    started = time.perf_counter()
    mask_secrets(hostile)
    assert time.perf_counter() - started < 1.0


def test_route_regexes_are_fast_on_hostile_input() -> None:
    started = time.perf_counter()
    python_routes(".include_router(a " * 26_000)
    assert time.perf_counter() - started < 1.0
