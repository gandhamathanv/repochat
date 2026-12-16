"""Dependency manifests → one ``repo_fact`` chunk per manifest (stdlib parsers only).

Supported: requirements*.txt, pyproject.toml (PEP 621, dependency-groups, Poetry),
package.json, go.mod, Cargo.toml. An unparseable manifest is logged and skipped: facts are an
enrichment, one broken file must not fail the whole ingest."""

from __future__ import annotations

import json
import logging
import re
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from app.ingestion.interfaces import FactExtractor, SourceFile, fact_extractors
from app.schemas.chunk import ChunkDraft

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger(__name__)

Section = tuple[str, list[str]]  # (label, entries)


def _requirements(text: str) -> tuple[str, list[Section]]:
    deps = []
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].strip()
        if line and not line.startswith(("#", "-")):
            deps.append(line)
    return "pip", [("dependencies", deps)]


def _poetry_entries(table: Any) -> list[str]:
    if not isinstance(table, dict):
        return []
    entries = []
    for name, spec in table.items():
        if name == "python":
            continue
        version = spec.get("version", "") if isinstance(spec, dict) else str(spec)
        entries.append(f"{name} {version}".strip())
    return entries


def _pyproject(text: str) -> tuple[str, list[Section]]:
    data = tomllib.loads(text)
    project = data.get("project", {})
    sections: list[Section] = [("dependencies", list(project.get("dependencies", [])))]
    for group, deps in project.get("optional-dependencies", {}).items():
        sections.append((f"optional [{group}]", list(deps)))
    for group, deps in data.get("dependency-groups", {}).items():
        sections.append((f"group [{group}]", [d for d in deps if isinstance(d, str)]))
    poetry = data.get("tool", {}).get("poetry", {})
    sections.append(("poetry dependencies", _poetry_entries(poetry.get("dependencies"))))
    for group, table in poetry.get("group", {}).items():
        sections.append((f"poetry group [{group}]", _poetry_entries(table.get("dependencies"))))
    name = project.get("name") or poetry.get("name")
    return ("python" + (f', project "{name}"' if name else "")), sections


def _package_json(text: str) -> tuple[str, list[Section]]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("package.json is not an object")
    sections: list[Section] = []
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        table = data.get(key) or {}
        sections.append((key, [f"{name} {version}" for name, version in table.items()]))
    scripts = data.get("scripts") or {}
    sections.append(("scripts", [f"{name} = {cmd}" for name, cmd in scripts.items()]))
    name = data.get("name")
    return ("npm" + (f', package "{name}"' if name else "")), sections


_GO_REQUIRE = re.compile(r"^\s*(?:require\s+)?([\w.\-/]+\.[\w.\-/]+)\s+(v[\w.\-+]+)", re.MULTILINE)
_GO_MODULE = re.compile(r"^module\s+(\S+)", re.MULTILINE)


def _go_mod(text: str) -> tuple[str, list[Section]]:
    deps = [f"{m.group(1)} {m.group(2)}" for m in _GO_REQUIRE.finditer(text)]
    module = _GO_MODULE.search(text)
    return ("go" + (f', module "{module.group(1)}"' if module else "")), [("require", deps)]


def _cargo(text: str) -> tuple[str, list[Section]]:
    data = tomllib.loads(text)
    sections = [
        (key, _poetry_entries(data.get(key))) for key in ("dependencies", "dev-dependencies")
    ]
    name = data.get("package", {}).get("name")
    return ("cargo" + (f', crate "{name}"' if name else "")), sections


Parser = Callable[[str], tuple[str, list[Section]]]


def parser_for(path: str) -> Parser | None:
    name = PurePosixPath(path).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        return _requirements
    return {
        "pyproject.toml": _pyproject,
        "package.json": _package_json,
        "go.mod": _go_mod,
        "cargo.toml": _cargo,
    }.get(name)


def manifest_chunk(file: SourceFile, text: str, parse: Parser) -> ChunkDraft | None:
    ecosystem, sections = parse(text)
    body = [f"{label}: {', '.join(entries)}" for label, entries in sections if entries]
    if not body:
        return None
    name = PurePosixPath(file.path).name
    content = "\n".join([f"Dependencies declared in {file.path} ({ecosystem}):", *body])
    return ChunkDraft(
        path=file.path,
        language=None,
        kind="repo_fact",
        symbol=f"dependencies ({name})",
        start_line=1,
        end_line=max(1, len(text.splitlines())),
        content=content,
    )


def extract_manifests(root: Path, files: Sequence[SourceFile]) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    for file in files:
        parse = parser_for(file.path)
        if parse is None:
            continue
        text = file.abs_path.read_text(encoding="utf-8", errors="replace")
        try:
            chunk = manifest_chunk(file, text, parse)
        except (ValueError, TypeError, AttributeError) as exc:  # tomllib/json errors are ValueError
            logger.warning(
                "manifest could not be parsed; skipped",
                extra={"file_path": file.path, "error": repr(exc)},
            )
            continue
        if chunk is not None:
            chunks.append(chunk)
    return chunks


@fact_extractors.register("manifests")
def build(container: Container) -> FactExtractor:
    return extract_manifests
