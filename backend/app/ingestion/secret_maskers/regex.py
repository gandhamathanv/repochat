"""Mask common credentials in text before it is embedded or sent to an LLM.

Runs in a worker thread over a whole file (so a PEM block can never straddle two chunks).
Every replacement keeps the number of lines unchanged so chunk line ranges stay accurate.
Every pattern is bounded or anchored so hostile input cannot make matching super-linear."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.ingestion.interfaces import SecretMasker, secret_maskers

if TYPE_CHECKING:
    from app.container import Container

MASK = "***MASKED***"

TOKEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),  # AWS access key id
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),  # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b"),  # GitHub fine-grained PAT
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),  # Google API key
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),  # Slack token
    re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+"),  # Slack webhook
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"),  # OpenAI / Anthropic keys
    re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}"),  # Stripe secret / restricted keys
    re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"),  # JWT
)

PEM_MAX_CHARS = 10_000
PEM_MARKER_CHARS = 64  # room for the END marker itself
PEM_BEGIN = re.compile(r"-----BEGIN[^-\n]{0,40}PRIVATE KEY-----")
PEM_END = re.compile(r"-----END[^-\n]{0,40}PRIVATE KEY-----")

_KEYWORDS = r"password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key"
# `password = "value"`, `"api_key": "value"`, `secret => 'value'`, `token_x := 'v'`: quoted
# literals only, so `token = None` or `password = os.environ["X"]` are left alone. There is no
# unbounded prefix: only the value is replaced, so the text before the keyword is irrelevant.
ASSIGNMENT = re.compile(
    rf"(?P<key>(?:{_KEYWORDS})[\w.-]{{0,64}}[\"']?[ \t]*(?::=|=>|[:=])[ \t]*)"
    r"(?P<quote>[\"'])(?P<value>[^\"'\n\r]{4,})(?P=quote)",
    re.IGNORECASE,
)

# Unquoted values for keys that END in a secret-ish word: `password: x` (YAML),
# `POSTGRES_PASSWORD: x`, `export API_KEY=x`, `aws_secret_access_key = x`. The value must run to
# the end of the line (or a comment), so `password: str,`, `token = f(x)`, `password: string;`
# and `secret = os.environ["X"]` are not matched; `$VAR`, `<placeholder>`, `{{ tpl }}` neither.
UNQUOTED_ASSIGNMENT = re.compile(
    r"^(?P<lead>[ \t]{0,100}(?:-[ \t]+)?(?:export[ \t]+)?"
    r"[\w.-]{0,64}?(?:password|passwd|secret|token|api[_-]?key|access[_-]?key"
    r"|private[_-]?key|secret[_-]?key)"
    r"(?P<op>[ \t]*[:=][ \t]*))"
    r"(?P<value>[^\s\"'#$<>{}\[\]()!&*|@:=%,;][^\s()\[\]]{3,199}?)(?<![,;])(?=[ \t]*(?:#.*)?\r?$)",
    re.IGNORECASE | re.MULTILINE,
)
_NON_SECRET_VALUES = frozenset({"none", "null", "nil", "true", "false", "undefined", "required"})
_CODE_IDENTIFIER = re.compile(r"[a-z_][a-z_.]*")

# `scheme://user:password@host` — only the password is replaced.
URI_CREDENTIALS = re.compile(
    r"(?P<head>://[^\s:/@\"'<>]{1,64}:)(?P<password>[^\s/@\"'<>${}%][^\s/@\"'<>]{0,127})@"
)
BEARER = re.compile(
    r"(?P<head>\bAuthorization[\"']?[ \t]*[:=][ \t]*[\"']?Bearer[ \t]+)"
    r"(?P<token>[A-Za-z0-9._~+/=-]{16,})",
    re.IGNORECASE,
)


def _mask_private_keys(text: str) -> str:
    out: list[str] = []
    cursor = 0
    for begin in PEM_BEGIN.finditer(text):
        if begin.start() < cursor:
            continue
        end = PEM_END.search(text, begin.end(), begin.end() + PEM_MAX_CHARS + PEM_MARKER_CHARS)
        if end is None:
            continue
        newlines = text.count("\n", begin.end(), end.start())
        out.append(text[cursor : begin.end()])
        out.append(f"\n{MASK}{chr(10) * (newlines - 1)}" if newlines else MASK)
        cursor = end.start()
    out.append(text[cursor:])
    return "".join(out)


def _mask_unquoted(match: re.Match[str]) -> str:
    value = match.group("value")
    lowered = value.lower()
    if lowered in _NON_SECRET_VALUES or MASK in value:
        return match.group(0)
    op = match.group("op")
    if "=" in op and op != "=" and _CODE_IDENTIFIER.fullmatch(value):
        return match.group(0)  # `token = token`, `self.api_key = api_key`: code, not a secret
    return f"{match.group('lead')}{MASK}"


def mask_secrets(text: str) -> str:
    text = _mask_private_keys(text)
    for pattern in TOKEN_PATTERNS:
        text = pattern.sub(MASK, text)
    text = BEARER.sub(lambda m: f"{m.group('head')}{MASK}", text)
    text = URI_CREDENTIALS.sub(lambda m: f"{m.group('head')}{MASK}@", text)
    text = ASSIGNMENT.sub(
        lambda m: f"{m.group('key')}{m.group('quote')}{MASK}{m.group('quote')}", text
    )
    return UNQUOTED_ASSIGNMENT.sub(_mask_unquoted, text)


@secret_maskers.register("regex")
def build(container: Container) -> SecretMasker:
    return mask_secrets
