from app.ingestion.chunkers.line_window import LineWindowChunker
from app.ingestion.chunkers.treesitter import TreeSitterChunker
from app.schemas.chunk import ChunkDraft
from tests.unit.ingestion.conftest import MakeFile

PYTHON = '''import os

X = 1


# helper comment
@decorator
def top(a):
    return a


class Service:
    """Doc."""

    attr = 1

    def one(self):
        return 1

    # about two
    def two(self):
        return 2


main()
'''

TYPESCRIPT = """import x from "y";
/** doc */
export function f(a: number): number { return a }
export const g = (x: number) => x;
export default class A extends B {
  y = 1;
  m() { return 1 }
}
interface I { a: string }
app.get("/x", h);
"""


def chunker(max_lines: int = 20) -> TreeSitterChunker:
    return TreeSitterChunker(max_lines, 2, LineWindowChunker(max_lines, 2))


def spans(chunks: list[ChunkDraft]) -> list[tuple[str | None, int, int]]:
    return [(c.symbol, c.start_line, c.end_line) for c in chunks]


def test_python_functions_classes_methods_and_module_code(make_file: MakeFile) -> None:
    chunks = chunker()(make_file("svc.py", "python"), PYTHON)
    assert spans(chunks) == [
        (None, 1, 3),
        ("top", 6, 9),
        ("Service", 12, 15),
        ("Service.one", 17, 18),
        ("Service.two", 20, 22),
        (None, 25, 25),
    ]
    assert all(c.kind == "code" and c.language == "python" for c in chunks)


def test_python_chunk_has_header_and_keeps_decorator_and_comment(make_file: MakeFile) -> None:
    top = chunker()(make_file("svc.py", "python"), PYTHON)[1]
    assert top.content.splitlines() == [
        "# path: svc.py | symbol: top",
        "# helper comment",
        "@decorator",
        "def top(a):",
        "    return a",
    ]


def test_typescript_exports_arrows_classes_and_interfaces(make_file: MakeFile) -> None:
    chunks = chunker()(make_file("web/a.ts", "typescript"), TYPESCRIPT)
    assert spans(chunks) == [
        (None, 1, 1),
        ("f", 2, 3),
        ("g", 4, 4),
        ("A", 5, 6),
        ("A.m", 7, 7),
        ("I", 9, 9),
        (None, 10, 10),
    ]
    assert chunks[1].content.startswith("// path: web/a.ts | symbol: f\n/** doc */")


def test_tsx_component_is_a_symbol(make_file: MakeFile) -> None:
    text = "export function App() {\n  return <div>hi</div>;\n}\n"
    chunks = chunker()(make_file("App.tsx", "tsx"), text)
    assert spans(chunks) == [("App", 1, 3)]


def test_javascript_class_methods(make_file: MakeFile) -> None:
    text = "class Repo {\n  find(id) {\n    return id;\n  }\n}\nmodule.exports = Repo;\n"
    chunks = chunker()(make_file("repo.js", "javascript"), text)
    assert spans(chunks) == [("Repo", 1, 1), ("Repo.find", 2, 4), (None, 6, 6)]


def test_go_methods_use_receiver_type(make_file: MakeFile) -> None:
    text = "package main\n\ntype S struct{}\n\nfunc (s *S) M() {}\n\nfunc F() {}\n"
    chunks = chunker()(make_file("main.go", "go"), text)
    assert spans(chunks) == [(None, 1, 1), ("S", 3, 3), ("S.M", 5, 5), ("F", 7, 7)]


def test_oversized_function_is_windowed_and_keeps_symbol(make_file: MakeFile) -> None:
    body = "\n".join(f"    x{i} = {i}" for i in range(12))
    chunks = chunker(max_lines=8)(make_file("big.py", "python"), f"def big():\n{body}\n")
    assert spans(chunks) == [("big", 1, 8), ("big", 7, 13)]


def test_syntax_error_falls_back_to_line_windows(make_file: MakeFile) -> None:
    chunks = chunker()(make_file("bad.py", "python"), "def broken(:\n    pass\n")
    assert spans(chunks) == [(None, 1, 2)]


def test_unsupported_language_falls_back_to_line_windows(make_file: MakeFile) -> None:
    chunks = chunker()(make_file("main.rb", "ruby"), "puts 'hi'\n")
    assert spans(chunks) == [(None, 1, 1)]


def test_text_file_falls_back(make_file: MakeFile) -> None:
    chunks = chunker()(make_file("README.md"), "# Hi\ntext\n")
    assert chunks[0].kind == "text"


def test_empty_file_has_no_chunks(make_file: MakeFile) -> None:
    assert chunker()(make_file("empty.py", "python"), "\n\n") == []


def test_chunks_cover_every_line_with_content(make_file: MakeFile) -> None:
    for path, language, text in [("svc.py", "python", PYTHON), ("a.ts", "typescript", TYPESCRIPT)]:
        chunks = chunker()(make_file(path, language), text)
        covered = {n for c in chunks for n in range(c.start_line, c.end_line + 1)}
        meaningful = {
            n for n, line in enumerate(text.split("\n"), 1) if any(ch.isalnum() for ch in line)
        }
        assert meaningful <= covered, path
