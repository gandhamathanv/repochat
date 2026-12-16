from pathlib import Path

from app.ingestion.chunkers.line_window import LineWindowChunker
from app.ingestion.fact_extractors.file_tree import extract_file_tree, tree_lines
from app.ingestion.fact_extractors.manifests import extract_manifests
from app.ingestion.fact_extractors.readme import ReadmeExtractor
from app.ingestion.fact_extractors.routes import extract_routes
from app.ingestion.interfaces import SourceFile
from app.schemas.chunk import ChunkDraft


def source(root: Path, rel: str, content: str, language: str | None = None) -> SourceFile:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return SourceFile(rel, path, language, len(content))


def lines_of(chunk: ChunkDraft) -> list[str]:
    return chunk.content.splitlines()


# ---- manifests -------------------------------------------------------------


def test_package_json_lists_deps_dev_deps_and_scripts(tmp_path: Path) -> None:
    text = (
        '{"name": "web", "dependencies": {"react": "19.3.1"},\n'
        ' "devDependencies": {"vite": "^7"}, "scripts": {"dev": "vite"}}\n'
    )
    [chunk] = extract_manifests(tmp_path, [source(tmp_path, "web/package.json", text)])
    assert chunk.kind == "repo_fact"
    assert (chunk.path, chunk.start_line, chunk.end_line) == ("web/package.json", 1, 2)
    assert lines_of(chunk) == [
        'Dependencies declared in web/package.json (npm, package "web"):',
        "dependencies: react 19.3.1",
        "devDependencies: vite ^7",
        "scripts: dev = vite",
    ]


def test_requirements_skip_comments_options_and_inline_comments(tmp_path: Path) -> None:
    text = "# core\nfastapi==0.1  # web\n-r base.txt\n\nuvicorn[standard]>=0.3\n"
    [chunk] = extract_manifests(tmp_path, [source(tmp_path, "requirements-dev.txt", text)])
    assert lines_of(chunk)[1] == "dependencies: fastapi==0.1, uvicorn[standard]>=0.3"


def test_pyproject_pep621_groups_and_poetry(tmp_path: Path) -> None:
    text = """
[project]
name = "svc"
dependencies = ["fastapi==0.1", "pydantic>=2"]
[project.optional-dependencies]
db = ["psycopg"]
[dependency-groups]
dev = ["pytest"]
[tool.poetry.dependencies]
python = "^3.12"
httpx = {version = "^0.28"}
"""
    [chunk] = extract_manifests(tmp_path, [source(tmp_path, "pyproject.toml", text)])
    assert lines_of(chunk) == [
        'Dependencies declared in pyproject.toml (python, project "svc"):',
        "dependencies: fastapi==0.1, pydantic>=2",
        "optional [db]: psycopg",
        "group [dev]: pytest",
        "poetry dependencies: httpx ^0.28",
    ]


def test_go_mod_and_cargo(tmp_path: Path) -> None:
    go = "module example.com/app\n\nrequire (\n\tgithub.com/gin-gonic/gin v1.10.0\n)\n"
    cargo = '[package]\nname = "cli"\n[dependencies]\nserde = { version = "1" }\nclap = "4"\n'
    chunks = extract_manifests(
        tmp_path, [source(tmp_path, "go.mod", go), source(tmp_path, "Cargo.toml", cargo)]
    )
    assert lines_of(chunks[0])[1] == "require: github.com/gin-gonic/gin v1.10.0"
    assert lines_of(chunks[1])[1] == "dependencies: serde 1, clap 4"


def test_broken_manifest_is_skipped(tmp_path: Path) -> None:
    files = [
        source(tmp_path, "package.json", "{not json"),
        source(tmp_path, "pyproject.toml", "[project\n"),
        source(tmp_path, "app.py", "x = 1", "python"),
    ]
    assert extract_manifests(tmp_path, files) == []


# ---- routes ----------------------------------------------------------------

FASTAPI = """from fastapi import APIRouter, FastAPI

app = FastAPI()
router = APIRouter(
    prefix="/users",
    tags=["users"],
)


@router.get("/")
async def list_users():
    return []


@router.post("/{user_id}/avatar")
def upload(user_id: int):
    return {}


@app.get("/health")
def health():
    return {}


app.include_router(router, prefix="/api")
"""

FLASK = """from flask import Blueprint, Flask

app = Flask(__name__)
bp = Blueprint("items", __name__, url_prefix="/items")


@app.route("/")
def index():
    return "hi"


@bp.route("/<int:item_id>", methods=["GET", "DELETE"])
def item(item_id):
    return ""
"""

EXPRESS = """const express = require("express");
const app = express();
const router = express.Router();

router.get("/:id", (req, res) => res.send("x"));
app.post('/login', login);
app.use("/api/items", router);
"""

CLIENT = """import axios from "axios";
export const load = () => axios.get("/users");
fetch.get("/nope");
"""


def test_fastapi_routes_with_router_and_include_prefix(tmp_path: Path) -> None:
    [chunk] = extract_routes(tmp_path, [source(tmp_path, "app/main.py", FASTAPI, "python")])
    assert (chunk.kind, chunk.symbol, chunk.start_line, chunk.end_line) == (
        "repo_fact",
        "api endpoints",
        10,
        20,
    )
    assert lines_of(chunk) == [
        "API endpoints defined in app/main.py (APIRouter, FastAPI):",
        "GET /api/users → app/main.py:10 (list_users)",
        "POST /api/users/{user_id}/avatar → app/main.py:15 (upload)",
        "GET /health → app/main.py:20 (health)",
    ]


def test_flask_routes_with_blueprint_prefix_and_methods(tmp_path: Path) -> None:
    [chunk] = extract_routes(tmp_path, [source(tmp_path, "app.py", FLASK, "python")])
    assert lines_of(chunk)[1:] == [
        "GET / → app.py:7 (index)",
        "GET /items/<int:item_id> → app.py:12 (item)",
        "DELETE /items/<int:item_id> → app.py:12 (item)",
    ]


def test_express_routes_with_use_prefix(tmp_path: Path) -> None:
    [chunk] = extract_routes(tmp_path, [source(tmp_path, "server.js", EXPRESS, "javascript")])
    assert lines_of(chunk) == [
        "API endpoints defined in server.js (Express):",
        "GET /api/items/:id → server.js:5",
        "POST /login → server.js:6",
    ]


def test_http_client_calls_are_not_routes(tmp_path: Path) -> None:
    client_py = 'import requests\nrequests.get("/x")\n'
    files = [
        source(tmp_path, "web/api.ts", CLIENT, "typescript"),
        source(tmp_path, "client.py", client_py, "python"),
    ]
    assert extract_routes(tmp_path, files) == []


# ---- file tree & readme ------------------------------------------------------


def test_tree_lines_indent_and_collapse_deep_dirs() -> None:
    paths = ["README.md", "app/main.py", "app/api/a.py", "app/api/v1/x.py", "app/api/v1/y.py"]
    assert tree_lines(paths, depth=3) == [
        "README.md",
        "app/",
        "  api/",
        "    a.py",
        "    v1/ (2 files)",
        "  main.py",
    ]


def test_file_tree_chunk_has_language_counts(tmp_path: Path) -> None:
    files = [
        SourceFile("a.py", tmp_path / "a.py", "python", 1),
        SourceFile("b.py", tmp_path / "b.py", "python", 1),
        SourceFile("README.md", tmp_path / "README.md", None, 1),
    ]
    [chunk] = extract_file_tree(tmp_path, files)
    assert (chunk.path, chunk.kind, chunk.symbol) == ("<repo>", "repo_fact", "file tree")
    assert lines_of(chunk)[0] == (
        "Repository file tree (3 indexed files; by language: python 2, text 1):"
    )


def test_readme_extractor_only_root_readme_as_repo_facts(tmp_path: Path) -> None:
    files = [
        source(tmp_path, "README.md", "# Project\nWhat it does.\n"),
        source(tmp_path, "docs/README.md", "# Nested\n"),
    ]
    chunks = ReadmeExtractor(LineWindowChunker(50, 5))(tmp_path, files)
    assert [(c.path, c.kind, c.symbol) for c in chunks] == [("README.md", "repo_fact", "Project")]
