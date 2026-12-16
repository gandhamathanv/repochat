"""Plug-and-play guard: nothing but the composition root imports a concrete implementation
from another area's implementation packages (those are reached via registries)."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"

# implementation packages: <area>.<package>.<module>
IMPLEMENTATION_PACKAGES = [
    "app.llm.providers",
    "app.llm.balancers",
    "app.llm.state_stores",
    "app.retrieval.embedders",
    "app.retrieval.vector_stores",
    "app.retrieval.keyword_indexes",
    "app.retrieval.fusions",
    "app.retrieval.repo_facts_sources",
    "app.retrieval.rerankers",
    "app.retrieval.retrievers",
    "app.ingestion.fetchers",
    "app.ingestion.file_filters",
    "app.ingestion.chunkers",
    "app.ingestion.fact_extractors",
    "app.ingestion.secret_maskers",
    "app.ingestion.job_runners",
    "app.ingestion.services",
    "app.generation.pipelines",
    "app.generation.rewriters",
    "app.generation.prompts",
    "app.guardrails.input_guards",
    "app.guardrails.output_guards",
    "app.usage.stores",
    "app.storage.registries",
    "app.storage.repo_files",
]


def module_name(path: Path) -> str:
    return ".".join(path.relative_to(APP.parent).with_suffix("").parts)


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def violations() -> list[str]:
    found = []
    for path in sorted(APP.rglob("*.py")):
        name = module_name(path)
        if name == "app.container":
            continue
        for imported in sorted(imported_modules(path)):
            for package in IMPLEMENTATION_PACKAGES:
                is_inside = imported.startswith(f"{package}.")
                if is_inside and not name.startswith(f"{package}"):
                    found.append(f"{name} imports {imported}")
    return found


def test_only_the_container_imports_concrete_implementations() -> None:
    assert violations() == []


def test_lint_detects_a_violation(tmp_path: Path) -> None:
    offender = tmp_path / "offender.py"
    offender.write_text("from app.retrieval.embedders.fastembed import FastEmbedder\n")
    assert "app.retrieval.embedders.fastembed" in imported_modules(offender)
