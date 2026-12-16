"""HTTP routes → ``repo_fact`` chunks ("API endpoints defined in <file>: METHOD path → file:line").

Regex-based, per file. Only receivers bound in the same file to a framework object count
(``FastAPI()``, ``APIRouter()``, ``Flask()``, ``Blueprint()``, ``express()``, ``Router()``), so
client calls such as ``axios.get('/x')`` or ``requests.get(...)`` are not mistaken for routes.
Router prefixes declared in the same file (``APIRouter(prefix=...)``, ``Blueprint(url_prefix=...)``,
``include_router(r, prefix=...)``, ``app.use('/p', r)``) are applied. Cross-file prefixes are not
resolved (backlog)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.ingestion.interfaces import FactExtractor, SourceFile, fact_extractors
from app.schemas.chunk import ChunkDraft

if TYPE_CHECKING:
    from app.container import Container

ROUTES_PER_CHUNK = 60
_CALL_WINDOW = 600

_PY_BINDING = re.compile(
    r"^(\w+)\s*(?::\s*\w+\s*)?=\s*(?:[\w.]+\.)?(FastAPI|APIRouter|Flask|Blueprint)\(", re.M
)
_PY_PREFIX = re.compile(r"\b(?:url_)?prefix\s*=\s*[\"']([^\"']*)[\"']")
_PY_DECORATOR = re.compile(
    r"^[ \t]*@(\w+)\.(get|post|put|patch|delete|head|options|route|api_route|websocket)"
    r"\(\s*[\"']([^\"']*)[\"']",
    re.M,
)
_PY_METHODS = re.compile(r"methods\s*=\s*[\[\(]([^\]\)]*)")
_DECORATOR_END = re.compile(r"\n[ \t]*(?:@|def |async def )")
_PY_DEF = re.compile(r"^[ \t]*(?:async\s+)?def\s+(\w+)", re.M)
_PY_INCLUDE = re.compile(
    r"\.(?:include_router|register_blueprint)\(\s*(\w+)[^)]{0,300}?\b(?:url_)?prefix\s*=\s*[\"']([^\"']*)[\"']"
)

_JS_BINDING = re.compile(
    r"\b(?:const|let|var)\s+(\w+)\s*(?::\s*[\w.]+\s*)?=\s*(?:express\s*\(\s*\)|(?:express\s*\.\s*)?Router\s*\()"
)
_JS_ROUTE = re.compile(
    r"\b(\w+)\s*\.\s*(get|post|put|patch|delete|all|options|head)\s*\(\s*([\"'`])([^\"'`]+)\3"
)
_JS_USE = re.compile(r"\b\w+\s*\.\s*use\s*\(\s*([\"'`])([^\"'`]+)\1\s*,\s*(\w+)\s*\)")

_PYTHON = {"python"}
_JS = {"javascript", "typescript", "tsx"}


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    line: int
    handler: str | None = None


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _join(prefix: str, path: str) -> str:
    if not prefix:
        return path or "/"
    return prefix.rstrip("/") + ("/" + path.lstrip("/") if path.strip("/") else "")


def python_routes(text: str) -> tuple[str, list[Route]]:
    bindings: dict[str, str] = {}
    prefixes: dict[str, str] = {}
    for match in _PY_BINDING.finditer(text):
        bindings[match.group(1)] = match.group(2)
        args = text[match.end() : match.end() + _CALL_WINDOW].split(")", 1)[0]
        if match.group(2) in {"APIRouter", "Blueprint"} and (prefix := _PY_PREFIX.search(args)):
            prefixes[match.group(1)] = prefix.group(1)
    for match in _PY_INCLUDE.finditer(text):
        if match.group(1) in bindings:
            prefixes[match.group(1)] = _join(match.group(2), prefixes.get(match.group(1), ""))
    routes: list[Route] = []
    for match in _PY_DECORATOR.finditer(text):
        receiver, verb, path = match.groups()
        if receiver not in bindings:
            continue
        if verb in {"route", "api_route"}:
            args = _DECORATOR_END.split(text[match.end() : match.end() + _CALL_WINDOW], 1)[0]
            listed = _PY_METHODS.search(args)
            methods = re.findall(r"[\"'](\w+)[\"']", listed.group(1)) if listed else ["GET"]
        else:
            methods = ["WS" if verb == "websocket" else verb.upper()]
        handler = _PY_DEF.search(text, match.end())
        for method in methods:
            routes.append(
                Route(
                    method.upper(),
                    _join(prefixes.get(receiver, ""), path),
                    _line_of(text, match.start()),
                    handler.group(1) if handler else None,
                )
            )
    framework = sorted(set(bindings.values()))
    return ", ".join(framework), routes


def js_routes(text: str) -> tuple[str, list[Route]]:
    bindings = {m.group(1) for m in _JS_BINDING.finditer(text)}
    prefixes = {m.group(3): m.group(2) for m in _JS_USE.finditer(text) if m.group(3) in bindings}
    routes = [
        Route(
            m.group(2).upper(),
            _join(prefixes.get(m.group(1), ""), m.group(4)),
            _line_of(text, m.start()),
        )
        for m in _JS_ROUTE.finditer(text)
        if m.group(1) in bindings
    ]
    return ("Express" if bindings else ""), routes


def file_routes(file: SourceFile, text: str) -> tuple[str, list[Route]]:
    if file.language in _PYTHON:
        return python_routes(text)
    if file.language in _JS:
        return js_routes(text)
    return "", []


def route_chunks(file: SourceFile, framework: str, routes: list[Route]) -> list[ChunkDraft]:
    chunks = []
    for index in range(0, len(routes), ROUTES_PER_CHUNK):
        part = routes[index : index + ROUTES_PER_CHUNK]
        lines = [
            f"{r.method} {r.path} → {file.path}:{r.line}" + (f" ({r.handler})" if r.handler else "")
            for r in part
        ]
        header = f"API endpoints defined in {file.path} ({framework}):"
        chunks.append(
            ChunkDraft(
                path=file.path,
                language=file.language,
                kind="repo_fact",
                symbol="api endpoints",
                start_line=part[0].line,
                end_line=part[-1].line,
                content="\n".join([header, *lines]),
            )
        )
    return chunks


def extract_routes(root: Path, files: Sequence[SourceFile]) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    for file in files:
        if file.language not in _PYTHON | _JS:
            continue
        text = file.abs_path.read_text(encoding="utf-8", errors="replace")
        framework, routes = file_routes(file, text)
        if routes:
            chunks.extend(route_chunks(file, framework, sorted(routes, key=lambda r: r.line)))
    return chunks


@fact_extractors.register("routes")
def build(container: Container) -> FactExtractor:
    return extract_routes
